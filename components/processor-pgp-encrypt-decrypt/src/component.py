import re
import base64
import logging
from typing import List, Union
from crypto.pgp import PGPEncryptor, PGPEncryptorException

from keboola.component.dao import TableDefinition, FileDefinition
from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

DaoObject = Union[TableDefinition, FileDefinition]

KEY_ENCRYPT_NAME = "name"
KEY_ENCRYPT_PATTERN = "pattern"

KEY_SOURCE = "source"
KEY_DESTINATION = "destination"

KEY_PRIVATE_KEY = "#private_key"
KEY_PUBLIC_KEY = "#public_key"
KEY_PASSPHRASE = "#passphrase"
KEY_ENCRYPT_DIRECTION = "direction"

ENCRYPT_REQUIRED = [KEY_PUBLIC_KEY]
DECRYPT_REQUIRED = [KEY_PRIVATE_KEY, KEY_PASSPHRASE]
REQUIRED_PARAMETERS = [[DECRYPT_REQUIRED, ENCRYPT_REQUIRED], KEY_ENCRYPT_DIRECTION]
REQUIRED_IMAGE_PARS = []


class Component(ComponentBase):
    def __init__(self):
        super().__init__()
        self.default_source = "files"
        self.default_destination = "tables"

    def run(self):
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        params = self.configuration.parameters

        encrypt_direction = params.get(KEY_ENCRYPT_DIRECTION)
        if encrypt_direction == "encrypt":
            self.default_source = "tables"
            self.default_destination = "files"

        destination = params.get(KEY_DESTINATION, self.default_destination)

        in_files = self.get_input_files()
        encryptor = self.get_encryptor()
        for in_file in in_files:
            logging.info(f"{encrypt_direction}ing {in_file.name} to {destination}")
            out_file = self.get_output_definition(in_file)
            try:
                self.encrypt_file(encryptor, in_file, out_file)
            except PGPEncryptorException as pgp_err:
                raise UserException(pgp_err)from pgp_err

    def get_input_files(self) -> List[DaoObject]:
        params = self.configuration.parameters
        source = params.get(KEY_SOURCE, self.default_source)
        if source == 'files':
            in_files = self.get_input_files_definitions(only_latest_files=False)
        elif source == 'tables':
            in_files = self.get_input_tables_definitions()
        else:
            raise UserException(
                f"Encryption source '{source}' is not supported. Only 'files' or 'tables'")
        return self.filter_files(in_files)

    def filter_files(self, in_files: List[DaoObject]) -> List[DaoObject]:
        params = self.configuration.parameters
        name = params.get(KEY_ENCRYPT_NAME)
        pattern = params.get(KEY_ENCRYPT_PATTERN)
        if name:
            return self.get_input_files_by_name(in_files, name)
        elif pattern:
            return self.get_input_files_by_pattern(in_files, pattern)
        else:
            return in_files

    @staticmethod
    def get_input_files_by_name(in_files: List[DaoObject], name: str) -> List[DaoObject]:
        return [file for file in in_files if file.name == name]

    @staticmethod
    def get_input_files_by_pattern(in_files: List[DaoObject], pattern: str) -> List[DaoObject]:
        return [file for file in in_files if re.findall(pattern, file.name)]

    def get_encryptor(self) -> PGPEncryptor:
        params = self.configuration.parameters

        private_key = params.get(KEY_PRIVATE_KEY)
        private_key = base64.b64decode(private_key)
        public_key = params.get(KEY_PUBLIC_KEY)
        public_key = base64.b64decode(public_key)
        passphrase = params.get(KEY_PASSPHRASE)
        return PGPEncryptor(private_key=private_key, public_key=public_key, passphrase=passphrase)

    def encrypt_file(self, encryptor: PGPEncryptor, in_file: DaoObject, out_file: DaoObject) -> None:
        params = self.configuration.parameters
        source = params.get(KEY_SOURCE, self.default_source)
        encrypt_direction = params.get(KEY_ENCRYPT_DIRECTION)

        if encrypt_direction == "encrypt":
            encryptor.encrypt_file(in_file, out_file)
        elif encrypt_direction == "decrypt":
            encryptor.decrypt_file(in_file, out_file)
        else:
            raise UserException(f"Cannot perform {encrypt_direction} on {source}, please make sure "
                                f"direction:{encrypt_direction} and source:{source} are valid")

    def get_output_definition(self, in_file: DaoObject) -> DaoObject:
        params = self.configuration.parameters
        destination = params.get(KEY_DESTINATION, self.default_destination)
        if destination == "tables":
            out_file = self.create_out_table_definition(in_file.name)
        elif destination == "files":
            out_file = self.create_out_file_definition(in_file.name)
        else:
            raise UserException(f"Destination '{destination}' does not exist, use 'tables' or 'files'")
        return out_file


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
