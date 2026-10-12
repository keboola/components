import logging
from datetime import datetime, timezone
import os

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException
from keboola.csvwriter import ElasticDictWriter
from keboola.utils import parse_datetime_interval

from client.okta_client import OktaClient
from client.mapping import mapping

# configuration variables
KEY_GROUP_CREDENTIALS = 'credentials'
KEY_GROUP_SYNC_OPTIONS = 'sync_options'
KEY_GROUP_DESTINATION = 'destination'

KEY_API_TOKEN = '#api_token'
KEY_ORG_URL = 'org_url'
KEY_ENDPOINT = 'endpoint'
KEY_SYNC_MODE = 'sync_mode'
KEY_SEARCH = 'search'
KEY_LOAD_TYPE = 'full_load'
KEY_OUTPUT_TABLE_NAME = 'output_table_name'
KEY_DATE_FROM = 'date_from'
KEY_DATE_TO = 'date_to'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_GROUP_CREDENTIALS, KEY_ENDPOINT]

primary_key = ["id"]


class Component(ComponentBase):

    def __init__(self):
        super().__init__()
        self.processed_rows = 0

    def run(self):
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        params = self.configuration.parameters

        credentials = self.configuration.parameters.get(KEY_GROUP_CREDENTIALS)
        sync_options = self.configuration.parameters.get(KEY_GROUP_SYNC_OPTIONS)
        destination = self.configuration.parameters.get(KEY_GROUP_DESTINATION)

        current_time = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

        token = credentials.get(KEY_API_TOKEN)
        org_url = credentials.get(KEY_ORG_URL)
        endpoint = params.get(KEY_ENDPOINT).lower()
        statefile = self.get_state_file()

        date_from, date_to = self.handle_sync_mode(sync_options, statefile, current_time)
        incremental_load = self.handle_load_type(destination)

        if date_from:
            self.validate_datetime_strings(date_from)
        if date_to:
            self.validate_datetime_strings(date_to)

        # Search
        if params.get(KEY_SEARCH, {}):
            if mapping.get(endpoint).get("supports_search", False):
                search = params.get(KEY_SEARCH)
            else:
                logging.warning(f"Endpoint {endpoint} does not support search function.")
                search = False
        else:
            search = False

        # Fieldnames
        if statefile.get("fieldnames", {}):
            fieldnames = statefile.get("fieldnames")
        else:
            fieldnames = []

        # Table name
        if destination.get(KEY_OUTPUT_TABLE_NAME, {}):
            output_table_name = destination.get(KEY_OUTPUT_TABLE_NAME)
            logging.info(f"Using custom table name: {output_table_name}")
        else:
            output_table_name = endpoint

        client = OktaClient(org_url, token)

        table_def = self.create_out_table_definition(name=output_table_name, incremental=incremental_load,
                                                     primary_key=primary_key)

        with ElasticDictWriter(table_def.full_path, fieldnames) as wr:
            wr.writeheader()
            for record in client.get_records(endpoint, date_from, date_to, search):
                wr.writerow(record)
                self.processed_rows += 1

        if self.processed_rows >= 1:
            self.write_manifest(table_def)
        else:
            os.remove(table_def.full_path)

        state_to_write = {
            "last_run_time": current_time,
            "columns": wr.fieldnames
        }
        self.write_state_file(state_to_write)
        logging.info(f"Saved run_time to statefile: {current_time}")
        logging.info(f"Processed rows: {self.processed_rows}")

    @staticmethod
    def validate_datetime_strings(s):
        format_str = '%Y-%m-%dT%H:%M:%S.%fZ'
        try:
            datetime.strptime(s, format_str)
            return
        except ValueError:
            raise UserException(f"Datetime string {s} cannot be parsed in a {format_str} format.")

    @staticmethod
    def get_date_from(sync_options, statefile, parser_dt_format):
        date_from_option = sync_options.get(KEY_DATE_FROM, "last run")

        if date_from_option == "last run":
            last_run_time = statefile.get("last_run_time")
            if last_run_time:
                logging.info("Sync mode: Incremental")
                logging.info(f"Loaded last_run_time from statefile: {last_run_time}")
                return last_run_time
            else:
                logging.info("last_run_time not found in statefile. Component will do full sync.")
                return False

        try:
            date_from, _ = parse_datetime_interval(date_from_option, "today", parser_dt_format)
        except TypeError as e:
            raise UserException(f"Cannot parse {date_from_option} as date.") from e
        return str(date_from) + "T00:00:00.000Z"

    @staticmethod
    def get_date_to(sync_options, current_time, parser_dt_format):
        date_to_option = sync_options.get(KEY_DATE_TO, False)

        if date_to_option == "now":
            return current_time
        elif date_to_option:
            try:
                date_to, _ = parse_datetime_interval(date_to_option, "today", parser_dt_format)
            except TypeError as e:
                raise UserException(f"Cannot parse {date_to_option} as date.") from e
            return str(date_to) + "T00:00:00.000Z"
        return False

    def handle_sync_mode(self, sync_options, statefile, current_time):
        sync_mode = sync_options.get(KEY_SYNC_MODE, {})
        parser_dt_format = "%Y-%m-%d"
        date_from = date_to = False

        if sync_mode == "incremental_sync":
            date_from = self.get_date_from(sync_options, statefile, parser_dt_format)
            date_to = self.get_date_to(sync_options, current_time, parser_dt_format)
        else:
            logging.info("Sync mode: Full Sync")

        return date_from, date_to

    @staticmethod
    def handle_load_type(destination):
        load_type = destination.get(KEY_LOAD_TYPE, {})
        if load_type == "incremental_load":
            logging.info("Load Type: Incremental")
            return True
        else:
            logging.info("Load Type: Full")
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
