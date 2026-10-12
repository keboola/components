"""
Template Component main class.

"""
import logging

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from configuration import Configuration, Endpoint
from mapbox_client import MapboxClient


class Component(ComponentBase):
    def __init__(self):
        super().__init__()

    def _init_configuration(self) -> None:
        self.validate_configuration_parameters(Configuration.get_dataclass_required_parameters())
        self._configuration: Configuration = Configuration.load_from_dict(self.configuration.parameters)

    def _init_client(self):

        token = self._configuration.credentials.pswd_api_token
        self.__client = MapboxClient(api_key=token)

    def run(self):
        """
        Main execution code
        """

        self._init_configuration()

        self._init_client()

        try:
            input_table = self.get_input_tables_definitions()[0]
        except Exception:
            raise UserException("No input table specified. Please provide one input table in the input mapping!")

        if self._configuration.endpoint == Endpoint.ISOCHRONE:

            if self._configuration.destination.table_name:
                out_table = self.create_out_table_definition(self._configuration.destination.table_name)
            else:
                out_table = self.create_out_table_definition(
                    self.environment_variables.config_row_id + '_isochrones.csv')

            self.__client.get_isochrone(in_file_name=input_table.full_path,
                                        out_file_name=out_table.full_path,
                                        lat_col=self._configuration.coordinates.latitude_column,
                                        long_col=self._configuration.coordinates.longitude_column,
                                        routing_profile=self._configuration.routing_profile.value,
                                        contours_type=self._configuration.isochrone_parameters.contours_type,
                                        contours=self._configuration.isochrone_parameters.contours_value
                                        )

            self.write_manifest(out_table)

        elif self._configuration.endpoint == Endpoint.DIRECTIONS_MATRIX:

            if self._configuration.destination.table_name:
                out_table = self.create_out_table_definition(self._configuration.destination.table_name)
            else:
                out_table = self.create_out_table_definition(
                    self.environment_variables.config_row_id + '_matrices.csv')

            self.__client.get_matrix(in_file_name=input_table.full_path,
                                     out_file_name=out_table.full_path,
                                     lat_col=self._configuration.coordinates.latitude_column,
                                     long_col=self._configuration.coordinates.longitude_column,
                                     routing_profile=self._configuration.routing_profile.value,
                                     destination_coordinates=self._configuration.destination_coordinates.destination_coordinates_column, # noqa
                                     annotations=self._configuration.matrix_parameters.annotations
                                     )

            self.write_manifest(out_table)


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
