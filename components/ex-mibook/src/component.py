"""
Template Component main class.

"""
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

from keboola.component.base import ComponentBase
from keboola.component.dao import TableDefinition
from keboola.component.exceptions import UserException
from keboola.csvwriter import ElasticDictWriter
from keboola.json_to_csv import Parser, TableMapping
from keboola.utils import parse_datetime_interval

from configuration import Configuration, SyncMode
from mibook_client import MiBookClient


def remove_attributes_prefix(input_data):
    if isinstance(input_data, dict):
        new_dict = {}
        for key, value in input_data.items():
            new_key = key.replace('@', '')
            new_dict[new_key] = remove_attributes_prefix(value)
        return new_dict
    elif isinstance(input_data, list):
        new_list = []
        for item in input_data:
            new_list.append(remove_attributes_prefix(item))
        return new_list
    else:
        return input_data


@dataclass
class WriterCacheRecord:
    writer: ElasticDictWriter
    table_definition: TableDefinition


# temp before fix is merged
def table_mappings_flattened_by_key(table_mapping: TableMapping) -> dict[str, TableMapping]:
    """
    Retrieve a flattened representation of the mapping structures. Returns dictionary structure where each mapping
    in the hierarchy is indexed by the table name.

    E.g. Table mapping with root table name `user` and child table `user_address` returns following strucutre:
    {"user": TableMapping, "user_address":TableMapping")

    Parameters:
    - path (Optional[str]): The object path for which the mapping should be retrieved.
                            If None, the full flattened mapping is returned.

    Returns:
    - Dict: Flattened representation of the mapping structure.
    """

    def _flatten_mapping(mapping: 'TableMapping', key='') -> Dict:
        flat_mappings = {}

        table_name = mapping.table_name
        if not key:
            key = table_name
        flat_mappings[key] = mapping

        for child_key, child_mapping in mapping.child_tables.items():
            # TODO: use dynamic separator
            new_key = f'{key}_{child_key}'
            flat_mappings.update(_flatten_mapping(child_mapping, new_key))

        return flat_mappings

    # recursively flatten
    full_mapping = _flatten_mapping(table_mapping)

    return full_mapping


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
        self.__client: MiBookClient
        self._writer_cache: dict[str, WriterCacheRecord] = dict()
        self._last_table_columns = self.get_state_file().get('table_columns', {})

    def _init_configuration(self) -> None:
        self.validate_configuration_parameters(Configuration.get_dataclass_required_parameters())
        self._configuration: Configuration = Configuration.load_from_dict(self.configuration.parameters)

    def _init_client(self):

        password = self._configuration.credentials.pswd_password
        username = self._configuration.credentials.username
        self.__client = MiBookClient(username, password)

    def run(self):
        """
        Main execution code
        """

        self._init_configuration()

        self._init_client()

        if self._configuration.sync_options.sync_mode == SyncMode.incremental_sync:
            logging.info("Running incremental sync")
            start_date_str = self._configuration.sync_options.start_date
            end_date_str = self._configuration.sync_options.end_date

            logging.info(f"start date: {start_date_str}, end date: {end_date_str}")
            start_date, end_date = parse_datetime_interval(start_date_str, end_date_str, strformat='%Y-%m-%d')

        else:
            logging.info("Running full sync (since 2000-01-01)")
            start_date = "2000-01-01"
            end_date = None
        # for tests
        sample_data = self.configuration.parameters.get('sample_data', False)
        bookings_data = self.__client.get_bookings(start_date, end_date, sample_data)

        bookings_ids = [booking["id"] for booking in bookings_data]

        logging.debug("bookings_ids: " + str(bookings_ids))
        with open(Path(__file__).parent.joinpath('parser_mapping.json')) as f:
            parser_mapping = json.loads(f.read())

        booking_parser = Parser(main_table_name="bookings",
                                table_mapping=TableMapping.build_from_mapping_dict(parser_mapping['bookings']),
                                analyze_further=True)

        parsed_data = booking_parser.parse_data(input_data=bookings_data)

        self.write_to_csv(parsed_data, 'bookings', booking_parser.table_mapping)

        logging.info("Getting portfolio details")
        mapping = TableMapping.build_from_mapping_dict(parser_mapping['booking_details'])
        parser = Parser(main_table_name="booking_portfolio",
                        table_mapping=mapping,
                        analyze_further=True)
        for booking_id in bookings_ids:
            details = self.__client.get_booking_details(booking_id, sample_data)

            parsed_data = parser.parse_data(input_data=details)

            for table_name, table_mapping in table_mappings_flattened_by_key(mapping).items():
                if table_name in parsed_data:
                    self.write_to_csv(parsed_data, table_name, table_mapping)

        logging.info("Writing result manifests")
        # finalize
        table_columns = dict()
        for table, cache_record in self._writer_cache.items():
            cache_record.writer.writeheader()
            cache_record.writer.close()
            self.write_manifest(cache_record.table_definition)
            table_columns[table] = cache_record.writer.fieldnames

        self.write_state_file({"table_columns": table_columns})
        if not self._writer_cache:
            logging.warning(f"There are no data for the selected period {start_date} - {end_date}")

    def write_to_csv(self, parsed_data: dict,
                     table_name: str,
                     table_mapping: TableMapping,
                     ) -> None:

        if not self._writer_cache.get(table_name):
            incremental_load = self._configuration.destination.load_type.is_incremental()
            # TODO: use table_mapping.table_name for name once fixed in Parser
            table_def = self.create_out_table_definition(f'{table_name}.csv',
                                                         primary_key=table_mapping.primary_keys,
                                                         incremental=incremental_load)
            columns = self._last_table_columns.get(table_name) or list(table_mapping.column_mappings.values())
            writer = ElasticDictWriter(table_def.full_path, columns)

            self._writer_cache[table_name] = WriterCacheRecord(writer, table_def)

        writer = self._writer_cache[table_name].writer
        for record in parsed_data[table_name]:
            writer.writerow(record)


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
