import csv
import logging
import os

import requests
from keboola.component.base import ComponentBase, sync_action
from keboola.component.exceptions import UserException
from keboola.component.sync_actions import SelectElement

from client import SageIntacctClient, SageIntacctClientConfig
from configuration import Configuration
from writer import SageIntacctWriter

URL_SUFFIX = os.environ.get("KBC_STACKID", "connection.keboola.com").replace("connection.", "")


class Component(ComponentBase):
    def __init__(self):
        super().__init__()
        self.cfg = Configuration(**self.configuration.parameters)
        self.client = self._init_client()

    def run(self):
        self.cfg.validate_for_run()

        # Get input table
        input_tables = self.get_input_tables_definitions()
        if not input_tables:
            raise UserException("No input table found. Please map an input table in the configuration.")
        input_table = input_tables[0]

        # Build column mapping
        column_mapping = {fm.source_column: fm.destination_field for fm in self.cfg.field_mapping}

        # Fetch field types from API for type casting
        field_types = {name: meta["type"] for name, meta in self.client.get_object_fields(self.cfg.endpoint).items()}
        logging.debug(f"Field types for {self.cfg.endpoint}: {field_types}")

        # Read input CSV and apply mapping
        records = []
        with open(input_table.full_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            # Validate source columns exist in input
            csv_columns = reader.fieldnames or []
            cols_to_check = list(column_mapping.keys())
            if self.cfg.key_field:
                cols_to_check.append(self.cfg.key_field)
            missing_columns = [col for col in cols_to_check if col not in csv_columns]
            if missing_columns:
                raise UserException(
                    f"Source columns not found in input table: {', '.join(missing_columns)}. "
                    f"Available columns: {', '.join(csv_columns)}"
                )

            for row in reader:
                mapped_record = {}
                for source_col, dest_field in column_mapping.items():
                    mapped_record[dest_field] = self._cast_value(row[source_col], field_types.get(dest_field, "string"))
                if self.cfg.key_field:
                    mapped_record[self.cfg.key_field] = row[self.cfg.key_field]
                records.append(mapped_record)

        if not records:
            logging.warning("Input table is empty, nothing to write.")
            return

        logging.info(f"Read {len(records)} records from input table '{input_table.name}'")

        # Write records to Sage Intacct
        writer = SageIntacctWriter(
            client=self.client,
            object_path=self.cfg.endpoint,
            write_mode=self.cfg.write_mode,
            key_field=self.cfg.key_field,
            batch_size=self.cfg.batch_size,
            continue_on_error=self.cfg.continue_on_error,
        )

        result = writer.write_records(records)

        # Log summary
        logging.info(
            f"Write complete. Total processed: {result.total_processed}, "
            f"Created: {result.created}, Updated: {result.updated}, Failed: {result.failed}"
        )

        if result.errors:
            for error in result.errors[:10]:
                logging.warning(f"Error: {error['error']}")
            if len(result.errors) > 10:
                logging.warning(f"... and {len(result.errors) - 10} more errors")

        if result.failed > 0:
            if self.cfg.continue_on_error:
                self._write_error_table(result.errors, column_mapping)
                logging.warning(
                    f"{result.failed} out of {result.total_processed} records failed. "
                    f"Failed records written to 'failed_records.csv'."
                )
            else:
                first_error = result.errors[0]["error"] if result.errors else "Unknown error"
                raise UserException(
                    f"{result.failed} out of {result.total_processed} records failed to write. "
                    f"First error: {first_error}"
                )

    def _write_error_table(self, errors: list[dict], column_mapping: dict[str, str]):
        """Write failed records with error details to an output table."""
        dest_fields = list(column_mapping.values())
        fieldnames = dest_fields + ["error_message"]

        out_table = self.create_out_table_definition("failed_records.csv")
        with open(out_table.full_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for entry in errors:
                row = {field: entry["record"].get(field, "") for field in dest_fields}
                row["error_message"] = entry["error"]
                writer.writerow(row)

        self.write_manifest(out_table)
        logging.info(f"Wrote {len(errors)} failed records to '{out_table.name}'")

    def _init_client(self) -> SageIntacctClient:
        auth = self.cfg.authorization
        client_id = auth.client_id
        client_secret = auth.client_secret
        username = auth.username

        if not client_id or not client_secret:
            raise UserException(
                "Client ID and Client Secret are required. "
                "Please configure '#client_id' and '#client_secret' under the 'authorization' block."
            )
        if not username:
            raise UserException(
                "Username is required. "
                "Please configure 'username' under the 'authorization' block (format: userId@companyId)."
            )

        config = SageIntacctClientConfig(
            client_id=client_id,
            client_secret=client_secret,
            username=username,
            entity=auth.entity or None,
        )
        return SageIntacctClient(config)

    def _get_table_columns_from_sapi(self, table_id: str) -> list[str]:
        """Fetch table columns from Keboola Storage API."""
        url = f"https://connection.{URL_SUFFIX}/v2/storage/tables/{table_id}"
        headers = {"X-StorageApi-Token": self.environment_variables.token}
        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
        except requests.Timeout:
            raise UserException("Timed out while fetching table columns from Keboola Storage API.")
        except requests.RequestException as e:
            raise UserException(f"Failed to fetch table columns from Keboola Storage API: {e}")
        return response.json().get("columns", [])

    @sync_action("list_endpoints")
    def list_endpoints(self) -> list[SelectElement]:
        return [SelectElement(value=obj) for obj in self.client.list_objects()]

    @sync_action("list_entities")
    def list_entities(self) -> list[SelectElement]:
        entities = self.client.list_entities()
        return [SelectElement(value=e["id"], label=f"{e['id']} - {e.get('name', '')}") for e in entities]

    def _fetch_api_fields(self, endpoint: str) -> tuple[list[dict], set[str]]:
        """Return (api_fields for UI metadata, set of writable field names)."""
        fields = self.client.get_object_fields(endpoint)
        api_fields = []
        writable = set()
        for name, meta in fields.items():
            if meta.get("readOnly", False):
                continue
            label = f"{name} (required)" if meta.get("required", False) else name
            api_fields.append({"field_name": name, "label": label})
            writable.add(name)
        return api_fields, writable

    @sync_action("load_entity_fields")
    def load_entity_fields(self) -> dict:
        endpoint = self.configuration.parameters.get("endpoint")
        if not endpoint:
            return {"type": "data", "data": {"_metadata_": {"api_fields": []}}}
        api_fields, _ = self._fetch_api_fields(endpoint)
        return {"type": "data", "data": {"_metadata_": {"api_fields": api_fields}}}

    @staticmethod
    def _cast_value(value: str, field_type: str):
        """Cast a string value to the expected API field type.

        Empty strings for non-string types become None (JSON null) since the API
        rejects empty strings for number/integer/boolean fields.
        """
        if field_type in ("number", "decimal", "currency", "float", "double"):
            if value == "":
                return None
            try:
                return float(value)
            except ValueError:
                return value
        if field_type in ("integer", "int", "long"):
            if value == "":
                return None
            try:
                return int(value)
            except ValueError:
                return value
        if field_type == "boolean":
            if value == "":
                return None
            return value.lower() in ("true", "1", "yes")
        return value

    @staticmethod
    def _normalize(name: str) -> str:
        """Normalize a field/column name for fuzzy matching: strip separators and lowercase."""
        return name.replace("_", "").replace("-", "").replace(" ", "").replace(".", "").lower()

    def _fuzzy_match(self, col: str, writable_field_names: set[str]) -> str:
        """Return the best matching API field name for col, or '' if none found.

        Priority:
        1. Exact match
        2. Case-insensitive match
        3. Normalized match (remove _, -, spaces, dots then lowercase)
        """
        if col in writable_field_names:
            return col
        col_lower = col.lower()
        for field in writable_field_names:
            if field.lower() == col_lower:
                return field
        col_norm = self._normalize(col)
        for field in writable_field_names:
            if self._normalize(field) == col_norm:
                return field
        return ""

    @sync_action("load_field_mapping")
    def load_field_mapping(self) -> dict:
        """Auto-populate field_mapping by matching input table columns to API field names."""
        endpoint = self.configuration.parameters.get("endpoint")
        if not endpoint:
            raise UserException("Please select an endpoint first.")

        input_mappings = self.configuration.tables_input_mapping
        if len(input_mappings) != 1:
            raise UserException(f"Exactly one input table must be configured. Found: {len(input_mappings)}")

        table_mapping = input_mappings[0]
        columns = (
            table_mapping.columns if table_mapping.columns else self._get_table_columns_from_sapi(table_mapping.source)
        )

        api_fields, writable_field_names = self._fetch_api_fields(endpoint)

        existing = {fm.source_column: fm.destination_field for fm in self.cfg.field_mapping}

        field_mapping = []
        for col in columns:
            if col in existing:
                destination = existing[col]
            else:
                destination = self._fuzzy_match(col, writable_field_names)
            field_mapping.append({"source_column": col, "destination_field": destination})

        cfg_data = self.cfg.model_dump(exclude={"authorization"})
        cfg_data["field_mapping"] = field_mapping
        return {
            "type": "data",
            "data": {
                **cfg_data,
                "_metadata_": {"api_fields": api_fields},
            },
        }


if __name__ == "__main__":
    try:
        comp = Component()
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
