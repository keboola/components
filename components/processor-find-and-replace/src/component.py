import logging
import shutil
from pathlib import Path
import os.path as pt
from fnmatch import fnmatch

from typing import Dict, List, Union
from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException
from keboola.component.dao import TableDefinition, FileDefinition

KEY_FILE_NAME_PATTERN = 'file_name'
KEY_REPLACE_DICT = 'replace_dict'

REQUIRED_PARAMETERS = [KEY_FILE_NAME_PATTERN, KEY_REPLACE_DICT]
REQUIRED_IMAGE_PARS = []


class Component(ComponentBase):
    def __init__(self):
        super().__init__()

    def run(self) -> None:
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        params = self.configuration.parameters

        file_name = params.get(KEY_FILE_NAME_PATTERN)
        replace_dict = params.get(KEY_REPLACE_DICT)

        self.validate_file_name(file_name)
        self.validate_replace_dict(replace_dict)

        in_files = self.get_input_files_definitions(only_latest_files=False)
        in_tables = self.get_input_tables_definitions()

        files_to_process = self.get_input_files_by_pattern(in_files, file_name)
        tables_to_process = self.get_input_files_by_pattern(in_tables, file_name)
        self.find_and_replace(files_to_process, "file", replace_dict)
        self.find_and_replace(tables_to_process, "table", replace_dict)

        files_to_move = self.get_omitted_input_files_by_pattern(in_files, file_name)
        tables_to_move = self.get_omitted_input_files_by_pattern(in_tables, file_name)
        self.move_files(files_to_move, "file")
        self.move_files(tables_to_move, "table")

    def find_and_replace(self, files: List, file_type: str, replace_dict: Dict) -> None:
        for input_file in files:
            logging.info(f"Replacing values in {file_type} {input_file.name}")
            output_file = self.get_output_definition(input_file, file_type)
            with open(input_file.full_path, "r") as in_file, open(output_file.full_path, "w") as out_file:
                for line in in_file.readlines():
                    for replace in replace_dict:
                        replacement_str = replace_dict[replace]
                        str_to_replace = replace
                        line = line.replace(str_to_replace, replacement_str)
                    out_file.write(line)

    def get_output_definition(self, in_file: Union[TableDefinition, FileDefinition],
                              destination: str) -> Union[TableDefinition, FileDefinition]:
        if destination == "table":
            out_file = self.create_out_table_definition(in_file.name)
        elif destination == "file":
            out_file = self.create_out_file_definition(in_file.full_name)
        else:
            raise UserException(f"Destination '{destination}' does not exist, use 'tables' or 'files'")
        return out_file

    @staticmethod
    def get_input_files_by_pattern(in_files: List[Union[TableDefinition, FileDefinition]],
                                   pattern: str) -> List[Union[TableDefinition, FileDefinition]]:
        return [file for file in in_files if fnmatch(file.name, pattern)]

    @staticmethod
    def get_omitted_input_files_by_pattern(in_files: List[Union[TableDefinition, FileDefinition]],
                                           pattern: str) -> List[Union[TableDefinition, FileDefinition]]:
        return [file for file in in_files if not fnmatch(file.name, pattern)]

    def move_files(self, files: List[Union[TableDefinition, FileDefinition]], file_type: str) -> None:
        for input_file in files:
            logging.info(
                f"{file_type} '{input_file.name}' not specified in configuration, moving to output")
            if file_type == "file":
                output_file = self.create_out_file_definition(input_file.name)
            elif file_type == "table":
                output_file = self.create_out_table_definition(input_file.name)
            else:
                raise UserException(f"File type {file_type} is invalid")
            self.move_file_to_out(input_file, output_file)

    def move_file_to_out(self, source, destination):
        if pt.isfile(source.full_path):
            shutil.copy(source.full_path, destination.full_path)
        elif pt.isdir(source.full_path):
            shutil.copytree(source.full_path, destination.full_path, dirs_exist_ok=True)
        if Path(f'{source.full_path}.manifest').exists():
            shutil.copy(f'{source.full_path}.manifest', f'{destination.full_path}.manifest')
        else:
            self.write_manifest(destination)

    @staticmethod
    def validate_file_name(file_name: str) -> None:
        if not isinstance(file_name, str):
            raise UserException("file_name parameter should be a string")

    @staticmethod
    def validate_replace_dict(replace_dict):
        if not isinstance(replace_dict, dict):
            raise UserException("replace_dict parameter should be a dictionary")
        for replace_str in replace_dict:
            if not isinstance(replace_dict[replace_str], str):
                raise UserException("Key value pairs of the replace_dict parameter should be strings")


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
