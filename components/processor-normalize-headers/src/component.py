import logging

from keboola.utils.header_normalizer import get_normalizer, NormalizerStrategy
from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException
from keboola.component.dao import FileDefinition, TableDefinition

from transliterate_header_normalizer import TransliterateHeaderNormalizer

KEY_DELIMITER = "delimiter"
KEY_ENCLOSURE = "enclosure"
KEY_MODE = "mode"
KEY_TRANSLITERATOR_MAPPER = "transliterator_mapper"

DEFAULT_DELIMITER = ","
DEFAULT_ENCLOSURE = "\""

REQUIRED_PARAMETERS = []
REQUIRED_IMAGE_PARS = []


class Component(ComponentBase):

    def __init__(self):
        super().__init__()

    def run(self) -> None:
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        params = self.configuration.parameters

        delimiter = params.get(KEY_DELIMITER, DEFAULT_DELIMITER)
        enclosure = params.get(KEY_ENCLOSURE, DEFAULT_ENCLOSURE)
        mode = params.get(KEY_MODE)

        # FILES
        input_files = self.get_input_files_definitions()
        for input_file in input_files:
            headers, end_of_header_index = self.normalize_file_header(delimiter, enclosure, input_file, mode)
            self.overwrite_file_headers(input_file, headers, end_of_header_index)

        # TABLES
        input_tables = self.get_input_tables_definitions(orphaned_manifests=True)
        for input_table in input_tables:
            headers, end_of_header_index = self.normalize_file_header(delimiter, enclosure, input_table, mode)
            output_table = self.overwrite_table_headers(input_table, headers, end_of_header_index)
            self.write_manifest(output_table)

    def normalize_file_header(self, delimiter, enclosure, input_file, mode):
        headers, end_of_header_index = self.get_header(input_file.full_path, enclosure, delimiter)
        header_normalizer = self.get_header_normalizer(mode)
        if header_normalizer:
            headers = header_normalizer.normalize_header(headers)
        return headers, end_of_header_index

    @staticmethod
    def get_header(input_file_path: str, enclosure: str, delimiter: str) -> tuple[list[str], int]:
        headers_raw = ""
        end_of_header_index = 0
        total_enclosure_count = 0
        with open(input_file_path, 'r') as in_file:
            for line in in_file:
                total_enclosure_count += line.count(enclosure)
                headers_raw += line
                if total_enclosure_count % 2 == 0:
                    break
                end_of_header_index += 1
            headers_raw = headers_raw.replace("\n", "").replace("\r\n", "")
            headers = headers_raw.split(delimiter)
        return headers, end_of_header_index

    def overwrite_file_headers(self, input_file: FileDefinition, headers: list[str], end_of_header_index: int) -> None:
        output_file = self.create_out_file_definition(input_file.name)
        self.write_new_output(end_of_header_index, headers, input_file.full_path, output_file.full_path)

    def overwrite_table_headers(self, input_table: TableDefinition, headers: list[str],
                                end_of_header_index: int) -> TableDefinition:
        output_table = self.create_out_table_definition(name=input_table.name, is_sliced=input_table.is_sliced,
                                                        destination=input_table.destination,
                                                        primary_key=input_table.primary_key,
                                                        schema=input_table.schema,
                                                        incremental=input_table.incremental,
                                                        table_metadata=input_table.table_metadata,
                                                        enclosure=input_table.enclosure,
                                                        delimiter=input_table.delimiter,
                                                        write_always=input_table.write_always,
                                                        has_header=input_table.has_header)
        self.write_new_output(end_of_header_index, headers, input_table.full_path, output_table.full_path)
        return output_table

    @staticmethod
    def write_new_output(end_of_header_index, headers, input_file_path, output_file_path):
        with open(input_file_path, 'r') as in_file, open(output_file_path, 'w') as out_file:
            out_file.write(",".join(headers))
            out_file.write("\n")
            for i, line in enumerate(in_file):
                if i > end_of_header_index:
                    out_file.write(line)

    def get_header_normalizer(self, mode):
        match mode:
            case "default":
                return get_normalizer(NormalizerStrategy.DEFAULT)
            case "transliterate":
                mapper = self.configuration.parameters.get(KEY_TRANSLITERATOR_MAPPER)
                if not mapper:
                    raise UserException("Transliterator mapper not provided.")
                return TransliterateHeaderNormalizer(transliterator_mapper=mapper)
            case _:
                raise UserException(f"Unknown header normalizer mode: {mode}")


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
