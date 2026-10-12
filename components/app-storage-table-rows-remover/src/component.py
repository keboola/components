"""
Template Component main class.

"""
import logging
from typing import List

from kbcstorage.client import Client
from keboola.component.base import ComponentBase, sync_action
from keboola.component.exceptions import UserException
# configuration variables
from keboola.component.sync_actions import SelectElement

import configuration
from kbc_scripts import kbcapi_scripts

KEY_API_TOKEN = '#api_token'
KEY_PRINT_HELLO = 'print_hello'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_PRINT_HELLO]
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
        self._configuration: configuration.Configuration

    def run(self):
        """
        Main execution code
        """

        self._init_configuration()
        for table in self._configuration.table_ids:
            where_clause = self._configuration.where_clause

            logging.info(f"Deleting values in table {table}, "
                         f"based on rule {where_clause.key} {where_clause.operation} {where_clause.value}")
            kbcapi_scripts.delete_table_rows(self._get_storage_token(), 'CURRENT_STACK',
                                             table,
                                             where_clause.key, where_clause.operation,
                                             [where_clause.value])
        logging.info("Finished")

    def _init_configuration(self):
        self.validate_configuration_parameters(configuration.Configuration.get_dataclass_required_parameters())
        self._configuration: configuration.Configuration = configuration.Configuration.load_from_dict(
            self.configuration.parameters)

    @sync_action('get_buckets')
    def get_available_buckets(self) -> List[SelectElement]:
        """
        Sync action for getting list of available buckets
        Returns:

        """
        sapi_client = Client(self._get_kbc_root_url(), self._get_storage_token())

        buckets = sapi_client.buckets.list()
        return [SelectElement(value=b['id'], label=f'({b["stage"]}) {b["name"]}') for b in buckets]

    @sync_action('get_tables')
    def get_available_tables(self) -> List[SelectElement]:
        """
        Sync action for getting list of available buckets
        Returns:

        """
        sapi_client = Client(self._get_kbc_root_url(), self._get_storage_token())
        bucket_id = self.configuration.parameters.get('bucket_id', None)
        if not bucket_id:
            raise UserException("You must select bucket first")
        tables = sapi_client.buckets.list_tables(bucket_id)
        return [SelectElement(value=b['id'], label=f'{b["name"]}') for b in tables]

    def _get_kbc_root_url(self):
        return f'https://{self.environment_variables.stack_id}'

    def _get_storage_token(self) -> str:
        return self.configuration.parameters.get('#storage_token') or self.environment_variables.token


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
