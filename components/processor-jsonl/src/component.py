"""
Template Component main class.

"""
import csv
import json
import logging

from keboola.component.base import ComponentBase
from keboola.component.dao import FileDefinition, TableDefinition
from keboola.component.exceptions import UserException

REQUIRED_PARAMETERS = []


class Component(ComponentBase):

    def __init__(self):
        super().__init__()

    def run(self):
        """
        Main execution code
        """
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        params = self.configuration.parameters

        add_source_column = params.get("add_source_column")
        fail_on_error = params.get("fail_on_error")

        destination = params.get("destination", {})
        table_name = destination.get("table_name", "converted_jsonl")

        columns = ["record"]
        if add_source_column:
            columns.append("source")

        incremental = destination.get("incremental", False)
        primary_key = destination.get("primary_key", [])
        nesting_separator = destination.get("pk_nesting_separator", '.')
        modified_primary_key = [item.replace(nesting_separator, '__') for item in primary_key]

        if not isinstance(primary_key, list):
            raise UserException(f"Primary key must be a list of strings. Primary key: {primary_key}")
        columns.extend(modified_primary_key)

        files = self.get_input_files_definitions()
        for jsonl in files:
            if self.is_jsonl_file(jsonl.full_path):
                table = self.create_out_table_definition(table_name, schema=columns, incremental=incremental,
                                                         primary_key=modified_primary_key)
                self.jsonl2csv(jsonl, table, primary_key, add_source_column, nesting_separator)
                self.write_manifest(table)
            else:
                msg = f"{jsonl.name} is not a valid jsonl file"
                if fail_on_error:
                    raise UserException(msg)
                logging.warning(msg)

    def jsonl2csv(self, jsonl: FileDefinition, table: TableDefinition, primary_key: list,
                  add_source_column: bool = False, pk_nesting_separator: str = '.') -> None:
        input_file_path = jsonl.full_path
        input_file_name = jsonl.name
        output_file_path = table.full_path

        with open(input_file_path, 'r', encoding='utf-8') as jsonl_file:
            with open(output_file_path, 'a', encoding='utf-8', newline='') as csv_file:
                csv_writer = csv.writer(csv_file)

                for line in jsonl_file:
                    data = []
                    json_data = json.loads(line)
                    data.append(json.dumps(json_data, ensure_ascii=False))

                    if add_source_column:
                        data.append(input_file_name)

                    if primary_key:
                        keys = self.get_primary_key_value(json_data, primary_key, pk_nesting_separator)
                        data.extend(keys.values())

                    csv_writer.writerow(data)

                logging.debug(f"jsonl file {input_file_path} has been converted to {output_file_path}")

    @staticmethod
    def get_primary_key_value(json_data: dict, primary_key: list, nesting_separator: str = '.') -> dict:
        """
        Tries to find an object defined by primary_key, for example ([id, customer.id]) in json_data and
        returns the found values as a dict
        """
        result = {}
        for pk in primary_key:
            keys = pk.split(nesting_separator)
            temp_data = json_data
            for key in keys:
                if key in temp_data:
                    temp_data = temp_data[key]
                else:
                    raise UserException(f"Primary Key {pk} not found in json {json_data}")
            else:
                result[pk] = temp_data
        return result

    @staticmethod
    def is_jsonl_file(file_path: str) -> bool:
        """Checks the first line of jsonl file to determine if the file is a valid json."""
        try:
            with open(file_path, 'r') as file:
                line = file.readline().strip()
                if line:
                    try:
                        json.loads(line)  # Attempt to parse the first line as JSON
                    except json.JSONDecodeError:
                        logging.debug(f"File {file_path} is not a valid jsonl file.")
                        return False
                else:
                    logging.debug(f"File {file_path} is empty.")
                    return False

                return True  # First line is either empty or valid JSON, likely JSONL

        except (IOError, OSError) as e:
            logging.debug(f"File {file_path} not found or cannot be opened: {e}")
            return False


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
