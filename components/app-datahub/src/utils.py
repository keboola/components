from dateutil.parser import parse, ParserError
from datetime import datetime
from definitions import field_type_mapping
import ast
import logging

from datahub.metadata.schema_classes import StringTypeClass
from datahub.api.entities.datajob import DataJob, DataFlow
from datahub.emitter.mce_builder import make_dataset_urn
import datahub.emitter.mce_builder as builder


ORCHESTRATOR = "keboola"


def _lst_of_dicts_to_row_as_dict(row: dict) -> dict:
    lst_of_dicts = ast.literal_eval(row["table_level_md"])
    return {k: v for d in lst_of_dicts for k, v in d.items()}


def get_dataset_urn(project_name, bucket_name, name):
    urn_pre = project_name + "." + bucket_name + "." + name
    return make_dataset_urn(platform=ORCHESTRATOR, name=urn_pre, env="PROD")


def get_field_type(field: str, row: dict):
    """
    Args:
        field: str
        row: dict
    Returns: Field type class
    """
    row_as_dict = _lst_of_dicts_to_row_as_dict(row)
    field_type = "STRING"  # default field type in case assigning logic fails
    if field in row_as_dict:
        try:
            fields = row_as_dict[field]
            for table_item in fields:
                if table_item.endswith("datatype.type"):
                    field_type = fields[table_item]
        except KeyError:
            field_type = "STRING"
        if field_type.lower() in field_type_mapping.keys():
            type_class = field_type_mapping[field_type.lower()]
            logging.debug(f"Field type: {field_type}, translated to type class: {str(type_class)}", )
        else:
            type_class = StringTypeClass
    else:
        type_class = StringTypeClass
    return type_class()


def get_native_field_type(field: str, row: dict) -> str:
    """
    Args:
        field: str
        row: dict
    Returns: Field type as string
    """
    row_as_dict = _lst_of_dicts_to_row_as_dict(row)
    field_type = "STRING"  # default field type in case assigning logic fails
    if field in row_as_dict:
        try:
            fields = row_as_dict[field]
            for table_item in fields:
                if table_item.endswith("datatype.type"):
                    field_type = fields[table_item]
        except KeyError:
            field_type = "STRING"
    return field_type


def get_field_description(field: str, row: dict) -> str:
    """
    Args:
        field:
        row:
    Returns: description as string
    """
    row_as_dict = _lst_of_dicts_to_row_as_dict(row)
    description = ""
    if field in row_as_dict:
        try:
            fields = row_as_dict[field]
            for table_item in fields:
                if table_item.endswith("description"):
                    description = fields[table_item]
        except KeyError:
            pass
    return description


def need_to_emit_alias_tag(row) -> bool:
    """
    Sets alias tag based on Keboola metadata.
    """
    if row["is_alias"] == "True":
        return True
    return False


def need_to_emit_deprecated_tag(row, deprecated_in):
    """
    Compares the last_change date from Keboola with current date.
    If the delta is bigger than param deprecated_in, tags the data as deprecated.
    """
    try:
        last_change = parse(row["last_change_date"])
    except ParserError:
        logging.info(f"Cannot decide if deprecated for {row['id']} due to last_change_date "
                     f"{row['last_change_date']} being unparsable")
        return False
    tz_info = last_change.tzinfo
    delta = datetime.now(tz_info) - last_change
    if delta.days > deprecated_in:
        return True
    return False


def make_upstream_urns(row, orchestration_id: str, cluster="PROD", orchestrator=ORCHESTRATOR):
    urn_list = []
    dataflow = (DataFlow(cluster=cluster, orchestrator=orchestrator, id=orchestration_id))
    for config_id in row["config_depends_on"]:
        datajob = DataJob(flow_urn=dataflow.urn, id=config_id)
        urn_list.append(datajob.urn)
    return urn_list


def extract_ip_port(url):
    if url.startswith("http://"):
        parts = url[len("http://"):].split(":")
        if len(parts) == 1:
            return parts[0], 80
        else:
            return parts[0], int(parts[1])
    elif url.startswith("https://"):
        parts = url[len("https://"):].split(":")
        if len(parts) == 1:
            return parts[0], 443
        else:
            return parts[0], int(parts[1])
    else:
        raise ValueError("Invalid URL format: " + url)


def build_input_datasets(batch, env="PROD", platform=ORCHESTRATOR):
    input_datasets = []
    for row in batch:
        urn = builder.make_dataset_urn(platform=platform, name=row["source_urn_pre"], env=env)
        input_datasets.append(urn)
    return input_datasets


def build_output_datasets(batch, env="PROD", platform=ORCHESTRATOR):
    output_datasets = []
    for row in batch:
        urn = builder.make_dataset_urn(platform=platform, name=row["destination_urn_pre"], env=env)
        output_datasets.append(urn)
    return output_datasets


def build_urn_pre(row):
    """
    Extracts the source and destination URN prefixes from the storage_inputs_sources and
    storage_outputs_destinations values in the given row, and adds them as new keys
    'source_urn_pre' and 'destination_urn_pre', respectively.

    If storage_inputs_sources or storage_outputs_destinations are empty, a warning will be logged,
    and the respective URN prefix will be set to a default value.

    Args:
        row (dict): A dictionary containing keys 'storage_inputs_sources', 'storage_outputs_destinations',
                    and 'project_name'.

    Returns:
        None. The function updates the given row dictionary in-place.
    """
    if not row["storage_inputs_sources"]:
        msg = f"config_id: {row['config_id']}, project_id: {row['project_id']}, name: {row['name']}"
        logging.debug(f"Empty storage_inputs_sources in row: {msg}")
        row["source_urn_pre"] = "EMPTY_SOURCE"
    else:
        source = row["storage_inputs_sources"].split(".", 1)[1] if "." in row["storage_inputs_sources"] else \
            row["storage_inputs_sources"]
        row["source_urn_pre"] = f"{row['project_name']}.{source}" if "." in row[
            "storage_inputs_sources"] else source

    if not row["storage_outputs_destinations"]:
        msg = f"config_id: {row['config_id']}, project_id: {row['project_id']}, name: {row['name']}"
        logging.debug(f"Empty storage_outputs_destinations in row: {msg}")
        row["destination_urn_pre"] = "EMPTY_DESTINATION"
    else:
        dest = row["storage_outputs_destinations"].split(".", 1)[1] if "." in row[
            "storage_outputs_destinations"] else \
            row["storage_outputs_destinations"]
        row["destination_urn_pre"] = f"{row['project_name']}.{dest}" if "." in row["storage_outputs_destinations"] \
            else dest
