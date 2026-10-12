import logging
import csv

from collections.abc import Callable
from timeit import default_timer as timer
from enum import Enum
from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from client import WarsawDataClient, WarsawDataClientException

# configuration variables
KEY_API_KEY = "#api_key"
KEY_ENDPOINTS = "endpoints"

REQUIRED_PARAMETERS = []
REQUIRED_IMAGE_PARS = []


class WarsawOpenDataEndpoints(Enum):
    TREES = "trees"
    GROUPS_OF_TREES = "groups_of_trees"
    FORESTS = "forests"
    GROUPS_OF_SHRUBS = "groups_of_shrubs"
    SHRUBS = "shrubs"
    BUS_STOPS = "bus_stops"
    MUNICIPAL_WASTE_SEGREGATION = "municipal_waste_segregation"
    INTERNET_ACCESS = "internet_access"
    PURPOSE_OF_COMPUTERS = "purpose_of_computers"
    GENERAL_OVERVIEW_OF_SCHOOLS = "general_overview_of_schools"
    EDUCATIONAL_INSTITUTIONS = "educational_institutions"


class Component(ComponentBase):
    def __init__(self):
        super().__init__()

    def run(self):
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        params = self.configuration.parameters

        client = self._init_client()
        endpoints = params.get(KEY_ENDPOINTS)

        for endpoint in endpoints:
            self._fetch_and_save_endpoint_data(client, endpoint)

    def _init_client(self) -> WarsawDataClient:
        api_key = self.configuration.parameters.get(KEY_API_KEY)
        client = WarsawDataClient(api_key)
        if not client.test_token():
            raise UserException("API Key is invalid")
        return client

    # TODO : Ignore "pregnant" code, its just a hackathon component
    def _fetch_and_save_endpoint_data(self, client: WarsawDataClient, endpoint: str) -> None:
        print(f"Fetching data of {endpoint}")
        start_time = timer()
        outfile = self.create_out_table_definition(f"{endpoint}.csv")
        get_method = self._get_data_fetching_method(client, endpoint)
        with open(outfile.full_path, "w") as out:
            try:
                for i, page in enumerate(get_method()):
                    if i % 10 == 0:
                        logging.info(f"Fetching page {i}")
                    if len(page) > 0:
                        fieldnames = list(page[0].keys())
                        outfile.columns = fieldnames.copy()
                        for i, fieldname in enumerate(outfile.columns):
                            if fieldname[0] == "_":
                                outfile.columns[i] = f"api_{fieldname}"
                    writer = csv.DictWriter(out, fieldnames=fieldnames)
                    writer.writerows(page)
            except WarsawDataClientException as error:
                raise UserException(error) from error
        logging.info(f"Fetching {endpoint} took {int(timer() - start_time)} seconds")
        self.write_manifest(outfile)

    @staticmethod
    def _get_data_fetching_method(client, endpoint) -> Callable:
        if endpoint == WarsawOpenDataEndpoints.TREES.value:
            get_method = client.get_trees
        elif endpoint == WarsawOpenDataEndpoints.GROUPS_OF_TREES.value:
            get_method = client.get_groups_of_trees
        elif endpoint == WarsawOpenDataEndpoints.FORESTS.value:
            get_method = client.get_forests
        elif endpoint == WarsawOpenDataEndpoints.GROUPS_OF_SHRUBS.value:
            get_method = client.get_groups_of_shrubs
        elif endpoint == WarsawOpenDataEndpoints.SHRUBS.value:
            get_method = client.get_shrubs
        elif endpoint == WarsawOpenDataEndpoints.BUS_STOPS.value:
            get_method = client.get_bus_stops
        elif endpoint == WarsawOpenDataEndpoints.MUNICIPAL_WASTE_SEGREGATION.value:
            get_method = client.get_municipal_waste_segregations
        elif endpoint == WarsawOpenDataEndpoints.INTERNET_ACCESS.value:
            get_method = client.get_internet_access
        elif endpoint == WarsawOpenDataEndpoints.PURPOSE_OF_COMPUTERS.value:
            get_method = client.get_purpose_of_computers
        elif endpoint == WarsawOpenDataEndpoints.GENERAL_OVERVIEW_OF_SCHOOLS.value:
            get_method = client.get_general_overview_of_schools
        elif endpoint == WarsawOpenDataEndpoints.EDUCATIONAL_INSTITUTIONS.value:
            get_method = client.get_educational_institutions
        else:
            raise UserException(f"Endpoint {endpoint} is not a valid Endpoint")
        return get_method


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
