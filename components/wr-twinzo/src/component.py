import logging

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from twinzo_client import TwinzoClient, TwinzoClientException

# configuration variables
KEY_CLIENT = 'client'
KEY_LOGIN = 'login'
KEY_PASSWORD = '#password'
KEY_API_KEY = '#api_key'
KEY_TOKEN = '#token'
KEY_WRITER_TYPE = "writer_type"

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_CLIENT, KEY_LOGIN, KEY_PASSWORD, KEY_API_KEY, KEY_WRITER_TYPE]


class Component(ComponentBase):

    def __init__(self):
        super().__init__()
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        params = self.configuration.parameters
        self.client = params.get(KEY_CLIENT)
        self.login = params.get(KEY_LOGIN)
        self.password = params.get(KEY_PASSWORD)
        self.api_key = params.get(KEY_API_KEY)
        self.token = params.get(KEY_TOKEN)
        self.writer_type = params.get(KEY_WRITER_TYPE)

        try:
            self.twinzo_client = TwinzoClient("https://api.twinzo.eu", self.api_key, self.client, self.login,
                                              self.password)
        except TwinzoClientException as e:
            raise UserException("Cannot initiate Twinzo Client, Please check credentials.") from e

    def run(self):
        """
        Main execution code
        """
        tables = self.get_input_tables_definitions()
        if self.writer_type == "sensors":
            for table in tables:
                self.process_sensor_data(table)
        elif self.writer_type == "devices":
            for table in tables:
                self.process_devices(table)
        else:
            raise UserException(f"Writer type {self.writer_type} is not supported.")
        logging.info("Script finished successfully.")

    def process_sensor_data(self, table):
        try:
            self.twinzo_client.post_sensor_data(table)
        except TwinzoClientException as e:
            raise UserException("Error occured when sending sensors data.") from e

    def process_devices(self, table):
        raise NotImplementedError(f"Cannot process table {table}, process_devices logic is not implemented yet.")
        """
        with open(table.full_path, 'r', encoding='utf-8') as t:
            reader = csv.DictReader(t)
            for row in reader:
                try:
                    self.twinzo_client.post_devices(row["id"],
                                                    row["mac"],
                                                    row["branch_id"],
                                                    row["sector_id"],
                                                    row["title"],
                                                    row["note"],
                                                    row["x"],
                                                    row["y"],
                                                    row["app_version"],
                                                    row["is_moving"],
                                                    row["fall_status"],
                                                    row["battery"],
                                                    row["device_type_id"],
                                                    row["login"],
                                                    row["position"],
                                                    row["geofence"],
                                                    row["geofence_range"]
                                                    )
                except TwinzoClientException as e:
                    raise UserException("Error occured when creating devices.") from e
        """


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
