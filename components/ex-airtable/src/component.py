import logging
from collections import OrderedDict
import os
from typing import Dict, Iterable, List, Optional, Set
from datetime import datetime, timezone
import dateparser

import pyairtable
import pyairtable.metadata
from keboola.component import ComponentBase
from keboola.component.base import sync_action
from keboola.component.dao import (
    TableDefinition,
    SupportedDataTypes,
    ColumnDefinition,
    BaseType,
)
from keboola.component.exceptions import UserException
from keboola.utils.header_normalizer import DefaultHeaderNormalizer
from pyairtable import Api, Base, retry_strategy, Table as ApiTable
from requests import HTTPError

from keboola.csvwriter import ElasticDictWriter
from transformation import ResultTable, RECORD_ID_FIELD_NAME, flatten_dict

# Configuration variables
KEY_API_KEY = "#api_key"
KEY_BASE_ID = "base_id"
KEY_TABLE_NAME = "table_name"
KEY_USE_VIEW = "use_view"
KEY_VIEW_NAME = "view_name"
KEY_FIELDS = "fields"
KEY_INCREMENTAL_LOAD = "incremental_loading"
KEY_GROUP_DESTINATION = "destination"

# Sync options variables
KEY_SYNC_OPTIONS = "sync_options"
KEY_SYNC_MODE = "sync_mode"
KEY_SYNC_MODE_INCREMENTAL = "incremental_sync"
KEY_SYNC_DATE_FROM = "date_from"
KEY_SYNC_DATE_TO = "date_to"

# State variables
KEY_STATE_LAST_RUN = "last_run"
KEY_TABLES_COLUMNS = "tables_columns"

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_API_KEY, KEY_BASE_ID, KEY_TABLE_NAME]
REQUIRED_IMAGE_PARS = []

RECORD_CREATED_TIME_FIELD_NAME = "record_created_time"

# VCR sanitizers, picked up by the keboola.datadirtest scaffolder while recording test cassettes.
# keboola.vcr is a test-only dependency, so the import is guarded and the component runs without it.
# - DefaultSanitizer: the token travels only in the Authorization header, which it drops (it keeps only
#   content-type, content-length and accept), plus any `#` value of the config.
# - AttachmentUrlSanitizer: attachment and thumbnail URLs are signed and expire (the signature is in the URL path, so
#   a query-parameter sanitizer cannot remove it). scrub_before_read makes the component read the redacted value too,
#   so the child table in expected/ is deterministic. A platform debug run uses these sanitizers as well, so any other
#   `url` (a user's own field, a button) must stay as it is.
try:
    from keboola.vcr import BodyFieldSanitizer, DefaultSanitizer

    class AttachmentUrlSanitizer(BodyFieldSanitizer):
        """Redacts `url` only in attachment objects and their thumbnails."""

        def _sanitize_dict(self, d: dict) -> dict:
            is_attachment = {"id", "url", "filename"} <= d.keys()
            is_thumbnail = {"url", "width", "height"} <= d.keys()
            if is_attachment or is_thumbnail:
                return super()._sanitize_dict(d)
            return {key: self._sanitize_value(value) for key, value in d.items()}

    VCR_SANITIZERS = [
        DefaultSanitizer(),
        AttachmentUrlSanitizer(fields=["url"], scrub_before_read=True),
    ]
except ImportError:
    VCR_SANITIZERS = []

SUB = "_"
HEADER_NORMALIZER = DefaultHeaderNormalizer(forbidden_sub=SUB)


def normalize_name(name: str):
    return HEADER_NORMALIZER.normalize_header([name])[0]


def process_record(record: Dict) -> Dict:
    fields = record["fields"]
    output_record = {
        RECORD_ID_FIELD_NAME: record["id"],
        RECORD_CREATED_TIME_FIELD_NAME: record["createdTime"],
        **fields,
    }
    return output_record


class OrderedElasticDictWriter(ElasticDictWriter):
    """ElasticDictWriter that appends new columns in first-seen order.

    The library version adds new columns in `set` order, which changes between runs (hash randomization).
    A deterministic column order keeps the CSV header and the manifest stable. This overrides a private method of
    the library; `tests/test_writing.py` guards it.
    """

    def _update_complete_header(self, columns):
        for column in columns:
            if column not in self.fieldnames:
                self.fieldnames.append(column)
        return self.fieldnames


class Component(ComponentBase):
    """
    Extends base class for general Python components. Initializes the CommonInterface
    and performs configuration validation.

    For easier debugging the data folder is picked up by default from `../data` path,
    relative to working directory.

    If `debug` parameter is present in the `config.json`, the default logger is set to verbose DEBUG mode.
    """

    def __init__(self):
        super().__init__()

        self.table_definitions: Dict[str, TableDefinition] = {}
        self.csv_writers: Dict[str, ElasticDictWriter] = {}
        self.table_primary_keys: Dict[str, List[str]] = {}
        # main-table columns produced by flattening an object value in this run; never typed from metadata
        self.flattened_columns: Set[str] = set()
        self._base_schema: Optional[dict] = None
        self.tables_columns = dict()
        self.incremental_destination: bool = False
        self.last_run = int()
        self.state = dict()

    def run(self):
        """
        Main execution code
        """
        # Check for missing configuration parameters
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        self.state = self.get_state_file()
        self.last_run = self.state.get(KEY_STATE_LAST_RUN, {}) or []
        self.state[KEY_STATE_LAST_RUN] = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        self.date_from = self._get_date_from()
        self.date_to = self._get_date_to()
        self.state[KEY_TABLES_COLUMNS] = self.tables_columns = self.state.get(
            KEY_TABLES_COLUMNS, {}
        )

        params: dict = self.configuration.parameters
        # Access parameters in data/config.json
        api_key: str = params[KEY_API_KEY]
        base_id: str = params[KEY_BASE_ID]
        table_id: str = params[KEY_TABLE_NAME]
        view_id: Optional[str] = params.get(KEY_VIEW_NAME)
        fields: Optional[List[str]] = params.get(KEY_FIELDS, None)
        self.incremental_destination: bool = params.get(
            KEY_GROUP_DESTINATION, {KEY_INCREMENTAL_LOAD: True}
        ).get(KEY_INCREMENTAL_LOAD)

        api_options = {}
        if self._fetching_is_incremental():
            api_options["formula"] = self._create_filter()
        if fields:
            api_options["fields"] = fields
        if view_id:
            api_options["view"] = view_id

        retry = retry_strategy(
            status_forcelist=(429, 500, 502, 503, 504), backoff_factor=0.5, total=10
        )

        field_types: Dict[str, SupportedDataTypes] = {}
        try:
            api_table = pyairtable.Table(
                api_key, base_id, table_id, retry_strategy=retry
            )
            destination_table_name = self._get_result_table_name(api_table, table_id)

            logging.info(f"Downloading table: {destination_table_name}")

            field_types = self._get_field_types(api_table, table_id)
            batches = (
                [process_record(r) for r in record_batch]
                for record_batch in api_table.iterate(**api_options)
            )
            self._write_tables(destination_table_name, batches, field_types)

        except HTTPError as err:
            self._handle_http_error(err)

        self.finalize_all_tables(field_types)
        self.write_state_file(self.state)

    def _get_base_schema(self, api_table: pyairtable.Table) -> dict:
        """Fetch the base schema once (the API call is cached for this run)."""
        if self._base_schema is None:
            self._base_schema = pyairtable.metadata.get_base_schema(api_table)
        return self._base_schema

    def _get_field_types(
        self, api_table: pyairtable.Table, table_id: str
    ) -> Dict[str, SupportedDataTypes]:
        """Map normalized Airtable field names of the main table to Keboola types. Any failure -> all STRING."""
        field_types: Dict[str, SupportedDataTypes] = {}
        try:
            tables = self._get_base_schema(api_table)["tables"]
            table = next(t for t in tables if table_id in (t["id"], t["name"]))
            for field in table.get("fields", []):
                field_types[normalize_name(field.get("name", ""))] = (
                    self._convert_airtable_type(field)
                )
        except Exception as e:
            logging.warning(
                f"Failed to fetch Airtable metadata: {e}. All fields will default to STRING."
            )
            return {}
        return field_types

    def _write_tables(
        self,
        destination_name: str,
        batches: Iterable[List[Dict]],
        field_types: Dict[str, SupportedDataTypes],
    ):
        """Write batches of processed records (main table and its child tables) to CSV writers."""
        written = False
        for records in batches:
            self.flattened_columns.update(self._get_flattened_columns(records))
            result_table = ResultTable.from_dicts(
                destination_name, records, id_column_names=[RECORD_ID_FIELD_NAME]
            )
            if result_table:
                self.process_table(result_table, is_main=True)
                written = True
        if not written:
            logging.warning("The result is empty!")

    @staticmethod
    def _get_flattened_columns(records: List[Dict]) -> Set[str]:
        """Normalized names of main-table columns that come from flattening object values (named as in ResultTable).

        Such a column can share its name with an Airtable field (e.g. `Owner` -> `Owner_id` and a field `Owner id`),
        so the field's type must not apply to it.
        """
        columns = set()
        for record in records:
            for key, value in record.items():
                if isinstance(value, dict):
                    columns.update(
                        normalize_name(k) for k in flatten_dict(value, parent_key=key)
                    )
        return columns

    def _get_writer(self, table: ResultTable, is_main: bool) -> ElasticDictWriter:
        """Create the writer of a table on first use, seeded with columns from the state."""
        name = table.name
        if name in self.csv_writers:
            return self.csv_writers[name]
        # PK columns first in PK order (the library takes the PK order from the schema order), then the rest
        # of the state columns in state order. Old states may keep e.g. parent_id before id.
        state_columns = self.tables_columns.get(name, [])
        fieldnames = [c for c in table.id_column_names if c in state_columns]
        fieldnames.extend(c for c in state_columns if c not in fieldnames)
        required = list(table.id_column_names)
        if is_main:
            required.append(RECORD_CREATED_TIME_FIELD_NAME)
        fieldnames.extend(c for c in required if c not in fieldnames)
        os.makedirs(self.tables_out_path, exist_ok=True)
        file_path = os.path.join(self.tables_out_path, f"{name}.csv")
        self.csv_writers[name] = OrderedElasticDictWriter(
            file_path=file_path, fieldnames=fieldnames
        )
        self.table_primary_keys[name] = list(table.id_column_names)
        return self.csv_writers[name]

    def process_table(self, table: ResultTable, is_main: bool = False):
        """Write a batch of table data (and its child tables) to the CSV writers."""
        table.rename_columns(normalize_name)
        table.name = normalize_name(table.name)

        csv_writer = self._get_writer(table, is_main)

        for row in table.to_dicts():
            try:
                csv_writer.writerow(row)
            except UnicodeEncodeError:
                new_row = self.remove_non_utf8(row)
                csv_writer.writerow(new_row)

        for child_table in table.child_tables.values():
            self.process_table(child_table)

    @staticmethod
    def remove_non_utf8(row_dict):
        new_row = {}
        for key, value in row_dict.items():
            if isinstance(value, str):
                original_value = value
                new_value = "".join(char for char in value if char.isprintable())

                if original_value != new_value:
                    logging.info(
                        f"Removed non-printable characters for key '{key}': '{new_value}'"
                    )

                new_row[key] = new_value

        return new_row

    @staticmethod
    def _convert_airtable_type(field) -> SupportedDataTypes:
        """Convert Airtable field type to Keboola SupportedDataTypes."""
        field_type = field.get("type", "")

        if field_type in ["number", "currency", "percent"]:
            return SupportedDataTypes.FLOAT
        elif field_type in ["autoNumber", "count", "rating"]:
            return SupportedDataTypes.INTEGER
        elif field_type == "checkbox":
            return SupportedDataTypes.BOOLEAN
        elif field_type == "date":
            return SupportedDataTypes.DATE
        elif field_type in ["dateTime", "createdTime", "lastModifiedTime"]:
            return SupportedDataTypes.TIMESTAMP
        else:
            return SupportedDataTypes.STRING

    def finalize_all_tables(
        self, field_types: Optional[Dict[str, SupportedDataTypes]] = None
    ):
        """Close writers, then write each manifest from the final CSV header (so they always match)."""
        field_types = field_types or {}
        for table_name, csv_writer in self.csv_writers.items():
            primary_key = self.table_primary_keys[table_name]
            is_main = RECORD_ID_FIELD_NAME in primary_key
            schema = OrderedDict()
            for column in list(csv_writer.fieldnames):
                if column == RECORD_CREATED_TIME_FIELD_NAME and is_main:
                    dtype = SupportedDataTypes.TIMESTAMP
                elif column in primary_key:
                    dtype = SupportedDataTypes.STRING
                elif is_main and column not in self.flattened_columns:
                    dtype = field_types.get(column, SupportedDataTypes.STRING)
                else:
                    dtype = SupportedDataTypes.STRING
                schema[column] = ColumnDefinition(
                    data_types=BaseType(dtype=dtype),
                    primary_key=column in primary_key,
                    nullable=column not in primary_key,
                )
            table_def = self.create_out_table_definition(
                name=f"{table_name}.csv",
                incremental=self.incremental_destination,
                primary_key=primary_key,
                has_header=True,
                schema=schema,
            )
            self.tables_columns[table_name] = list(csv_writer.fieldnames)
            csv_writer.writeheader()
            csv_writer.close()
            self.write_manifest(table_def)

    def _fetching_is_incremental(self) -> bool:
        params = self.configuration.parameters
        loading_options = params.get(KEY_SYNC_OPTIONS, {})
        load_type = loading_options.get(KEY_SYNC_MODE)
        return load_type == "incremental_sync"

    def _get_date_from(self) -> Optional[str]:
        params = self.configuration.parameters
        loading_options = params.get(KEY_SYNC_OPTIONS, {})
        incremental = self._fetching_is_incremental()
        return (
            self._get_parsed_date(loading_options.get(KEY_SYNC_DATE_FROM))
            if incremental
            else None
        )

    def _get_date_to(self) -> Optional[str]:
        params = self.configuration.parameters
        loading_options = params.get(KEY_SYNC_OPTIONS, {})
        incremental = self._fetching_is_incremental()
        return (
            self._get_parsed_date(loading_options.get(KEY_SYNC_DATE_TO))
            if incremental
            else None
        )

    @staticmethod
    def _handle_http_error(error: HTTPError):
        json_message = error.response.json()["error"]

        if error.response.status_code == 401:
            message = (
                "Request failed. Invalid credentials. Please verify your PAT token and the scopes allowed. "
                f"Detail: {json_message['type']}, {json_message['message']}"
            )
        else:
            message = f"Request failed: {json_message['type']}. Details: {json_message['message']}"
        raise UserException(message) from error

    def _get_result_table_name(
        self, api_table: pyairtable.Table, table_name: str
    ) -> str:
        destination_name = self.configuration.parameters.get(
            KEY_GROUP_DESTINATION, {}
        ).get(KEY_TABLE_NAME, "")

        if not destination_name:
            # see comments in list_fields() why it is necessary to use get_base_schema()
            tables = self._get_base_schema(api_table)
            destination_name = next(
                table["name"] for table in tables["tables"] if table["id"] == table_name
            )
        return destination_name

    def _get_parsed_date(self, date_input: Optional[str]) -> Optional[str]:
        if not date_input:
            parsed_date = None
        elif date_input.lower() in ["last", "last run"] and self.last_run:
            parsed_date = dateparser.parse(self.last_run)
        elif date_input.lower() in ["now", "today"]:
            parsed_date = datetime.now(timezone.utc)
        elif date_input.lower() in ["last", "last run"] and not self.last_run:
            parsed_date = dateparser.parse("1990-01-01")
        else:
            try:
                parsed_date = dateparser.parse(date_input).date()
            except (AttributeError, TypeError) as err:
                raise UserException(f"Cannot parse date input {date_input}") from err
        if parsed_date:
            parsed_date = parsed_date.strftime("%Y-%m-%d %H:%M:%S")
        return parsed_date

    def _create_filter(self) -> str:
        date_from = f"SET_TIMEZONE('{self._get_date_from()}','UTC')"
        date_to = f"SET_TIMEZONE('{self._get_date_to()}','UTC')"
        c_time = "SET_TIMEZONE(CREATED_TIME(),'UTC')"
        l_time = "SET_TIMEZONE(LAST_MODIFIED_TIME(),'UTC')"
        if_not = f"IF(NOT(LAST_MODIFIED_TIME()),{c_time},{l_time})"
        after = f"IS_AFTER({if_not},{date_from})"
        before = f"IS_BEFORE({if_not},{date_to})"
        filter = f"AND({after},{before})"
        return filter

    def _get_table_in_base_schema(self):
        params: dict = self.configuration.parameters
        api_key: str = params.get(KEY_API_KEY)
        if not api_key:
            raise UserException("API key or personal token is missing")
        base_id: str = params.get(KEY_BASE_ID)
        if not base_id:
            raise UserException("Base ID is missing")
        table_name: str = params.get(KEY_TABLE_NAME)
        if not table_name:
            raise UserException("ResultTable name is missing")
        table = ApiTable(api_key, base_id, table_name)
        base_schema = pyairtable.metadata.get_base_schema(table)
        table_record = None
        for record in base_schema.get("tables", []):
            if record["id"] == table_name:
                table_record = record
                break
        return table_record

    def _list_table_attributes(self, key):
        table = self._get_table_in_base_schema()
        if not table:
            return []
        attributes = [
            dict(value=field["id"], label=f"{field['name']} ({field['id']})")
            for field in table.get(key, [])
        ]
        return attributes

    @sync_action("list_fields")
    def list_fields(self):
        fields = self._list_table_attributes("fields")
        return fields

    @sync_action("list_views")
    def list_views(self):
        views = self._list_table_attributes("views")
        return views

    @sync_action("list_bases")
    def list_bases(self):
        params: dict = self.configuration.parameters
        api_key: str = params.get(KEY_API_KEY)
        if not api_key:
            raise UserException("API key or personal token missing")
        api = Api(api_key)
        bases = pyairtable.metadata.get_api_bases(api)
        resp = [
            dict(value=base["id"], label=f"{base['name']} ({base['id']})")
            for base in bases["bases"]
        ]
        return resp

    @sync_action("testConnection")
    def test_connection(self):
        params: dict = self.configuration.parameters
        api_key: str = params.get(KEY_API_KEY)
        if not api_key:
            raise UserException("API key or personal token missing")
        api = Api(api_key)
        try:
            pyairtable.metadata.get_api_bases(api)
        except Exception as e:
            raise UserException("Login failed! Please check your API Token.") from e

    @sync_action("list_tables")
    def list_tables(self):
        params: dict = self.configuration.parameters
        api_key: str = params.get(KEY_API_KEY)
        if not api_key:
            raise UserException("API key or personal token is missing")
        base_id: str = params.get(KEY_BASE_ID)
        if not base_id:
            raise UserException("Base ID is missing")
        base = Base(api_key, base_id)
        tables = pyairtable.metadata.get_base_schema(base)
        resp = [
            dict(value=table["id"], label=f"{table['name']} ({table['id']})")
            for table in tables["tables"]
        ]
        return resp


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = Component()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
