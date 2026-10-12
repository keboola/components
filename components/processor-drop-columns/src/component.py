"""
Template Component main class.

"""
import csv
import glob
import logging
import os
import shutil
from copy import copy
from pathlib import Path
from typing import List

from keboola.component.base import ComponentBase
from keboola.component.dao import TableDefinition
from keboola.component.exceptions import UserException

# configuration variables
KEY_TABLE_MAPPING = 'table_mapping'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_TABLE_MAPPING]
REQUIRED_IMAGE_PARS = []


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

    def run(self):
        """
        Main execution code
        """

        self.validate_configuration_parameters(REQUIRED_PARAMETERS)

        input_tables = self.get_input_tables_definitions()

        mapping = self.configuration.parameters["table_mapping"]

        for t in input_tables:
            matched_key = self._get_table_matched_key(t)
            if not matched_key:
                # just move the files
                self._copy_table_to_out(t)
                self._copy_manifest_to_out(t)
            else:
                self.remove_columns(t, mapping[matched_key])

        # move files
        if os.path.exists(self.files_in_path):
            shutil.copytree(self.files_in_path, self.files_out_path, dirs_exist_ok=True)

    def _copy_manifest_to_out(self, t: TableDefinition):
        """
        Copy manifest as is if exists.
        Args:
            t:

        Returns:

        """
        if t.get_manifest_dictionary():
            new_path = os.path.join(self.tables_out_path, Path(t.full_path).name + '.manifest')
            shutil.copy(t.full_path + '.manifest', new_path)

    def _copy_table_to_out(self, t: TableDefinition):
        if Path(t.full_path).is_dir():
            shutil.copytree(t.full_path, Path(self.tables_out_path).joinpath(t.name))
        else:
            shutil.copy(t.full_path, Path(self.tables_out_path).joinpath(t.name))

    def remove_columns(self, input_table: TableDefinition, columns_to_drop: List[str]):

        if input_table.is_sliced:
            input_files = glob.iglob(input_table.full_path + '/*', recursive=False)
        else:
            input_files = [input_table.full_path]

        write_header = len(input_table.column_names) < 1

        input_header = self._get_header_columns(input_table)

        if invalid := [c for c in columns_to_drop if c not in input_header]:
            raise UserException(f'Some columns are not present in the header of the matched table "{input_table.name}"'
                                f': {invalid}. '
                                f'Please check the column names and use some of the available columns: {input_header}')

        new_header = [h for h in input_header if h not in columns_to_drop]
        out_table_def = copy(input_table)
        out_table_def.stage = 'out'
        out_table_def.full_path = out_table_def.full_path.replace(self.tables_in_path, self.tables_out_path)

        if input_table.is_sliced or input_table.column_names:
            columns_to_drop = [c for c in out_table_def.column_names if c not in new_header]
            for c in columns_to_drop:
                out_table_def.delete_column(c)

        for in_file in input_files:

            if input_table.is_sliced:
                Path(out_table_def.full_path).mkdir(exist_ok=True)
                out_path = Path(out_table_def.full_path).joinpath(Path(in_file).name).as_posix()
            else:
                out_path = out_table_def.full_path

            with open(in_file, 'r') as fin, open(out_path, 'w+') as fout:
                reader = csv.DictReader(fin, fieldnames=input_header if input_table.column_names else None,
                                        delimiter=input_table.delimiter, quotechar=input_table.enclosure)
                writer = csv.DictWriter(fout, fieldnames=new_header, extrasaction='ignore',
                                        delimiter=input_table.delimiter, quotechar=input_table.enclosure)
                if write_header:
                    writer.writeheader()
                for row in reader:
                    writer.writerow(row)

            out_table_def.full_path = out_table_def.full_path.replace(self.tables_in_path, self.tables_out_path)
            self.write_manifest(out_table_def)

    def _get_header_columns(self, t: TableDefinition) -> List[str]:
        """
        Returns actual header of the table. From manifest or from the file itself.
        Args:
            t:

        Returns:

        """
        if t.is_sliced or t.column_names:
            header = t.column_names
        else:
            with open(t.full_path, encoding='utf-8') as input:
                delimiter = t.delimiter
                enclosure = t.enclosure
                reader = csv.DictReader(input, lineterminator='\n', delimiter=delimiter, quotechar=enclosure)
                header = reader.fieldnames

        return header

    def _get_table_matched_key(self, table: TableDefinition) -> str:
        patterns = [k for k in list(self.configuration.parameters[KEY_TABLE_MAPPING].keys()) if k.endswith('*')]
        matched_key = None
        for p in patterns:
            pat = p.replace("*", '')
            if table.name.startswith(pat):
                matched_key = p
        if table.name in list(self.configuration.parameters[KEY_TABLE_MAPPING].keys()):
            matched_key = table.name
        return matched_key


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
