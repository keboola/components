"""
Template Component main class.

"""
import csv
import glob
import os
import shutil
import sys
import logging
from pathlib import Path
import copy

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from keboola.component.dao import TableDefinition

# configuration variables
KEY_CONVERT_TO = 'convert_to'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_CONVERT_TO]

# the following is an override for _csv.Error: field larger than field limit (131072)
# source: https://stackoverflow.com/questions/15063936/csv-error-field-larger-than-field-limit-131072
maxInt = sys.maxsize

while True:
    # decrease the maxInt value by factor 10
    # as long as the OverflowError occurs.
    try:
        csv.field_size_limit(maxInt)
        logging.debug(f"CSV max field size is set to {maxInt}.")
        break
    except OverflowError:
        maxInt = int(maxInt / 10)


class Component(ComponentBase):

    def __init__(self):
        super().__init__()
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)

    def run(self):
        """
        Main execution code
        """
        params = self.configuration.parameters

        tables = self.get_input_tables_definitions()
        for t in tables:
            self.convert_column_case(t, params.get(KEY_CONVERT_TO))

        # move files
        if os.path.exists(self.files_in_path):
            shutil.copytree(self.files_in_path, self.files_out_path, dirs_exist_ok=True)

    def convert_column_case(self, t: TableDefinition, convert_to: str):

        new_definition = TableDefinition(t.name).build_from_manifest(t.full_path + '.manifest')
        new_column_names = self._get_new_names(t.column_names, convert_to)
        new_pkey_names = self._get_new_names(t.primary_key, convert_to)

        self.change_table_definition(new_definition, new_column_names, new_pkey_names)

        if t.is_sliced:
            # is sliced header-less files in a folder
            self.change_table_definition(t, new_column_names, new_pkey_names)
            all_slices = glob.glob(t.full_path + '/*')
            for slice_file in all_slices:
                self._process_csv_file(slice_file, t.delimiter, t.enclosure, new_column_names, convert_to,
                                       contains_header=False)

        elif t.column_names:
            write_header = False
            if t.stage == 'in':
                write_header = True

            self._process_csv_file(t.full_path, t.delimiter, t.enclosure, new_column_names, convert_to,
                                   contains_header=write_header)

        else:
            self._process_csv_file(t.full_path, t.delimiter, t.enclosure, new_column_names, convert_to,
                                   contains_header=True)

        new_definition.full_path = new_definition.full_path.replace(self.tables_in_path, self.tables_out_path)
        self.write_manifest(new_definition)

    @staticmethod
    def _get_new_names(columns: list, convert_to: str) -> list:
        if convert_to == "uppercase":
            new_columns = [s.upper() for s in columns]
        elif convert_to == "lowercase":
            new_columns = [s.lower() for s in columns]
        else:
            raise UserException("Parameter convert_to can only be 'uppercase' or 'lowercase'.")
        return new_columns

    @staticmethod
    def change_table_definition(table: TableDefinition, new_column_names: list, new_pkey_names: list = None):
        old_table = copy.deepcopy(table)
        old_column_names = list(old_table.schema.keys())

        table.delete_columns(old_column_names)

        for old_name, new_name in zip(old_column_names, new_column_names):
            table.add_column(new_name, old_table.schema[old_name])

            if old_name in table.table_metadata.column_metadata:
                table.table_metadata.column_metadata[new_name] = table.table_metadata.column_metadata.pop(old_name)

        table.primary_key = new_pkey_names

    def _process_csv_file(self, file_path: str, delimiter, enclosure, new_header, convert_to,
                          contains_header: bool = False):

        new_path = file_path.replace(self.tables_in_path, self.tables_out_path)
        Path(new_path).parent.mkdir(exist_ok=True)
        with open(file_path, encoding='utf-8') as from_file, open(new_path, mode="w", encoding='utf-8') as to_file:
            delimiter = delimiter
            enclosure = enclosure
            reader = csv.reader(from_file, lineterminator='\n', delimiter=delimiter, quotechar=enclosure)
            writer = csv.writer(to_file, lineterminator='\n', delimiter=delimiter, quotechar=enclosure)

            if contains_header:
                for i, row in enumerate(reader):
                    if i == 0:  # Modify the header
                        if not new_header:
                            new_header = self._get_new_names(row, convert_to)
                        writer.writerow(new_header)
                    else:
                        writer.writerow(row)
            else:
                for row in reader:
                    writer.writerow(row)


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
