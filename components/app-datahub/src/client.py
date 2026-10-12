import ast
import logging
import http.client
import ssl
import json
import socket
import backoff

from typing import List, Optional

import datahub.configuration.common
import requests.exceptions
from datahub.api.entities.datajob import DataJob, DataFlow
import datahub.emitter.mce_builder as builder
from datahub.emitter.mcp import MetadataChangeProposalWrapper
from datahub.emitter.rest_emitter import DatahubRestEmitter
from datahub.emitter.mce_builder import make_data_platform_urn, make_tag_urn
from datahub.configuration.common import ConfigurationError, OperationalError
from datahub.ingestion.graph.client import DataHubGraph, DatahubClientConfig
from datahub.metadata.schema_classes import (
    DatasetPropertiesClass,
    ChangeTypeClass,
    AuditStampClass,
    OtherSchemaClass,
    SchemaMetadataClass,
    SchemaFieldClass,
    SchemaFieldDataTypeClass,
    GlobalTagsClass,
    TagAssociationClass, DataJobInputOutputClass, TimeStampClass)

from utils import (
    ORCHESTRATOR,
    get_field_type,
    get_native_field_type,
    get_field_description,
    need_to_emit_alias_tag,
    need_to_emit_deprecated_tag,
    make_upstream_urns,
    extract_ip_port,
    build_input_datasets,
    build_output_datasets,
    build_urn_pre)


class DataHubClientException(Exception):
    pass


class DataHubClient:

    def __init__(self, server_address, datahub_token, current_time_unix, deprecated_in: int = 90):
        self.server_address = server_address
        self.datahub_token = datahub_token
        self.current_time_unix = current_time_unix
        self.deprecated_in = deprecated_in

        try:
            self.emitter = self.get_emitter()
            self.graph = self.get_graph()
        except requests.exceptions.JSONDecodeError:
            raise DataHubClientException("Received invalid response from DataHub server "
                                         "when initializing DataHub client.")
        except requests.exceptions.InvalidURL as e:
            raise DataHubClientException(f"Invalid URL when initializing DataHub client: {e}")
        except requests.exceptions.ConnectionError as e:
            raise DataHubClientException(f"Cannot connect to {self.server_address}") from e

    def get_emitter(self):
        return DatahubRestEmitter(gms_server=self.server_address, token=self.datahub_token, extra_headers={})

    def get_graph(self):
        try:
            return DataHubGraph(DatahubClientConfig(server=self.server_address, token=self.datahub_token))
        except ConfigurationError as e:
            if "connected to the frontend instead of the GMS endpoint" in str(e):
                raise DataHubClientException(
                    "Invalid server address. Please check if the address points to the GMS endpoint.") from e
            else:
                raise DataHubClientException("Cannot Initialize DataHub Graph.") from e

    def emit_properties(self, row, dataset_urn) -> None:
        dataset_properties = DatasetPropertiesClass(
            description=row['description'],
            name=row['name'],
            lastModified=TimeStampClass(
                time=self.current_time_unix, actor="urn:li:corpuser:ingestion"
            ),
            customProperties={
                'primary_key': row['primary_key'],
                'last_imported': str(row['last_import_date']),  # metadata,
                'last_changed': str(row['last_change_date']),  # metadata,
                'rows_count': str(row['rows_count']),  # metadata,
                'data_size': str(row['data_size_bytes'])  # metadata,
            })

        metadata_event = MetadataChangeProposalWrapper(
            entityType="dataset",
            changeType=ChangeTypeClass.UPSERT,
            entityUrn=dataset_urn,
            aspectName="datasetProperties",
            aspect=dataset_properties)

        self.emitter.emit(metadata_event)

    def emit_schema(self, row, dataset_urn) -> None:
        """Method responsible for creating datasets."""
        event = MetadataChangeProposalWrapper(
            entityType="dataset",
            changeType=ChangeTypeClass.UPSERT,
            entityUrn=dataset_urn,
            aspectName="schemaMetadata",
            aspect=SchemaMetadataClass(
                schemaName=row['name'],  # not used
                platform=make_data_platform_urn(ORCHESTRATOR),  # important <- platform must be an urn
                version=1,
                # when the source system has a notion of versioning of schemas, insert this in, otherwise
                # leave as 0
                hash="",
                platformSchema=OtherSchemaClass(rawSchema="__insert raw schema here__"),
                lastModified=AuditStampClass(
                    time=self.current_time_unix, actor="urn:li:corpuser:ingestion"
                ),
                fields=self._get_schema_metadata(row)
            ))

        self._emit_schema_with_retry(event)

    @backoff.on_exception(backoff.expo, OperationalError, max_tries=5)
    def _emit_schema_with_retry(self, event):
        self.emitter.emit(event)

    def _get_schema_metadata(self, row):
        fields: List[SchemaFieldClass] = []
        for field in ast.literal_eval(row["table_columns"]):
            schema_field = SchemaFieldClass(
                fieldPath=field,
                type=SchemaFieldDataTypeClass(type=get_field_type(field, row)),
                nativeDataType=get_native_field_type(field, row),
                description=get_field_description(field, row),
                lastModified=AuditStampClass(
                    time=self.current_time_unix, actor="urn:li:corpuser:ingestion"
                )
            )
            fields.append(schema_field)
        return fields

    def emit_tags(self, row, tags, dataset_urn) -> None:
        tags_to_add = []
        for tag in tags:
            if tag == "stage":
                bucket_id = row["bucket_id"]
                tags_to_add.append("stage-" + str(bucket_id.split(".")[0]))

            if tag == "is_alias":
                if need_to_emit_alias_tag(row):
                    tags_to_add.append(tag)

            if tag == "is_deprecated":
                if need_to_emit_deprecated_tag(row, self.deprecated_in):
                    tags_to_add.append(tag)

        if len(tags_to_add) > 0:
            for tag_to_add in tags_to_add:

                try:
                    current_tags: Optional[GlobalTagsClass] = self.graph.get_aspect(
                        entity_urn=dataset_urn,
                        aspect_type=GlobalTagsClass,
                    )
                except requests.exceptions.HTTPError:
                    logging.warning(f"Cannot fetch existing tags for urn: {dataset_urn}")
                    current_tags = None

                tag_to_add = make_tag_urn(tag_to_add)
                tag_association_to_add = TagAssociationClass(tag=tag_to_add)

                need_write = False
                if current_tags:
                    if tag_to_add not in [x.tag for x in current_tags.tags]:
                        current_tags.tags.append(TagAssociationClass(tag_to_add))
                        need_write = True
                else:
                    current_tags = GlobalTagsClass(tags=[tag_association_to_add])
                    need_write = True
                if need_write:
                    event: MetadataChangeProposalWrapper = MetadataChangeProposalWrapper(
                        entityUrn=dataset_urn,
                        aspect=current_tags,
                    )
                    try:
                        self.graph.emit(event)
                    except OperationalError as e:
                        raise DataHubClientException(
                            f"Encountered error when emitting tag {tag_to_add} for dataset_urn: "
                            f"{dataset_urn}") from e

    def emit_dataflow(self, row: dict,
                      cluster: str = "PROD",
                      orchestrator: str = ORCHESTRATOR) -> None:

        dataflow = DataFlow(cluster=cluster,
                            orchestrator=orchestrator,
                            id=row["id"],
                            name=row["name"],
                            description=row["description"])
        dataflow.properties["created_time"] = row["created_time"]
        dataflow.properties["is_disabled"] = row["is_disabled"]
        dataflow.properties["is_deleted"] = row["is_deleted"]
        dataflow.emit(self.emitter)
        logging.debug(f"Emitted dataflow for orchestration {row['name']}")

    def emit_datajob(self, row, orchestration_id, config_id, cluster="PROD", orchestrator=ORCHESTRATOR,
                     emit_tags: bool = False):
        urn_list = make_upstream_urns(row, orchestration_id=orchestration_id)
        dataflow = DataFlow(cluster=cluster, orchestrator=orchestrator, id=orchestration_id)

        if row["config_depends_on"]:
            datajob = DataJob(flow_urn=dataflow.urn,
                              id=config_id,
                              name=row["config_name"],
                              description=row["config_description"],
                              upstream_urns=urn_list)
        else:
            datajob = DataJob(flow_urn=dataflow.urn,
                              id=config_id,
                              name=row["config_name"],
                              description=row["config_description"])

        datajob.properties["mode"] = row["mode"]
        datajob.properties["continue_on_failure"] = row["continue_on_failure"]
        datajob.properties["enabled"] = row["enabled"]
        datajob.properties["config_created"] = row["config_created"]
        datajob.properties["config_component_type"] = row["config_component_type"]
        datajob.properties["config_is_deleted"] = row["config_is_deleted"]

        if emit_tags:
            datajob.tags = {row["config_component_type"]}

        datajob.emit(self.emitter)
        logging.debug(f"Emitted datajob for config with name {row['config_name']}")

    def create_keboola_logo(self):

        headers_list = {
            "Accept": "*/*",
            "User-Agent": "Thunder Client (https://www.thunderclient.com)",
            "Authorization": f"Bearer {self.datahub_token}",
            "Content-Type": "application/json"
        }

        payload = json.dumps({
            "entity": {
                "value": {
                    "com.linkedin.metadata.snapshot.DataPlatformSnapshot": {
                        "aspects": [
                            {
                                "com.linkedin.dataplatform.DataPlatformInfo": {
                                    "datasetNameDelimiter": ".",
                                    "name": "keboola",
                                    "type": "OTHERS",
                                    "logoUrl": "https://avatars.githubusercontent.com/u/1424387?s=200&v=4"
                                }
                            }
                        ],
                        "urn": "urn:li:dataPlatform:keboola"
                    }
                }
            }})

        try:
            ip, port = extract_ip_port(self.server_address)
            logging.info(f"Inferred hostname/ip: {ip}, port: {port}")
        except ValueError:
            logging.info(
                f"Unable to Obtain url/hostname and port from DataHub server address: {self.server_address} "
                f"This means that the component cannot emit Keboola logo into target DataHub instance.")
            return

        conn = http.client.HTTPConnection(ip, port)

        try:
            conn.request("POST", "/entities?action=ingest", payload, headers_list)
            response = conn.getresponse()
            if response.status == 200:
                logging.info("Keboola logo has been emitted successfully")
            else:
                logging.warning(
                    f"Failed to emit Keboola logo. Response status: {response.status}, reason: {response.reason},"
                    f" content: {response.read()}")
        except (ssl.SSLError, socket.gaierror) as e:
            logging.error(f"Cannot emit Keboola logo due to error: {e}")
        except Exception as e:
            logging.error(f"Cannot emit Keboola logo due to unspecified error: {e}")

    def _process_emitting_dataset(self, batch, orchestrator=ORCHESTRATOR, cluster="PROD"):
        datajob_input_output = DataJobInputOutputClass(
            inputDatasets=build_input_datasets(batch),
            outputDatasets=build_output_datasets(batch)
        )
        # Construct a MetadataChangeProposalWrapper object.
        # NOTE: This will overwrite all the existing lineage information associated with this job.
        urn = builder.make_data_job_urn(
                orchestrator=orchestrator, flow_id=set(item["orchestration_id"] for item in batch).pop(),
                job_id=set(item["config_id"] for item in batch).pop(), cluster=cluster)

        datajob_input_output_mcp = MetadataChangeProposalWrapper(
            entityType="dataJob",
            changeType=ChangeTypeClass.UPSERT,
            entityUrn=urn,
            aspectName="dataJobInputOutput",
            aspect=datajob_input_output)

        self.emitter.emit_mcp(datajob_input_output_mcp)

    def emit_dataset(self, batch):
        for row in batch:
            build_urn_pre(row)
        try:
            self._process_emitting_dataset(batch)
        except datahub.configuration.common.OperationalError as e:
            raise DataHubClientException(e) from e
