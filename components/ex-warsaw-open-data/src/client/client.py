from keboola.http_client import HttpClient
from requests.exceptions import HTTPError
from typing import Generator, Dict

BASE_URL = "https://api.um.warszawa.pl/api/3/action"

GET_ENDPOINT = "wfsstore_get"
GET_BUS = "dbtimetable_get"
ENDPOINT_DATASTORE = "datastore_search"

ID_BUS_STOPS = "b27f4c17-5c50-4a5b-89dd-236b282bc499"

ID_BUSES = "f2e5503e-927d-4ad3-9500-4ab9e55deb59"

# ECO IDS
ID_SHRUBS = "0b1af81f-247d-4266-9823-693858ad5b5d"
ID_GROUPS_OF_SHRUBS = "4b792a76-5349-4aad-aa16-dadaf0a74be3"
ID_FORESTS = "75bedfd5-6c83-426b-9ae5-f03651857a48"
ID_TREES = "ed6217dd-c8d0-4f7b-8bed-3b7eb81a95ba"
ID_GROUPS_OF_TREES = "913856f7-f71b-4638-abe2-12df14334e1a"
ID_MUNICIPAL_WASTE_SEGREGATION = "64b9d66c-d134-4a87-9f24-258676e9e498"

# Edukacija

ID_INTERNET_ACCESS = "0a131e16-ec7f-4502-9b62-8f8af58d8cfd"
ID_PURPOSE_OF_COMPUTERS = "e22be977-f15d-42e6-843a-55fd0a0d756e"
ID_GENERAL_OVERVIEW_OF_SCHOOLS = "f9f7ffd8-d268-417e-991a-1553bae5936d"
ID_EDUCATIONAL_INSTITUTIONS = "1cae4865-bb17-4944-a222-0d0cdc377951"

MAX_LIMIT = 5000


class WarsawDataClientException(Exception):
    pass


class WarsawDataClient(HttpClient):
    def __init__(self, api_key):
        self.api_key = api_key
        super().__init__(BASE_URL)

    def get_endpoint(self, endpoint: str, data_id: str) -> Dict:
        try:
            params = {"id": data_id, "limit": MAX_LIMIT}
            return self.get(endpoint_path=endpoint, params=params)  # noqa does return dict
        except HTTPError as http_err:
            raise WarsawDataClientException(http_err) from http_err

    def get_buses(self) -> Generator:
        headers = {"Authorization": self.api_key}
        params = {"id": ID_BUSES, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, headers, MAX_LIMIT)

    def get_municipal_waste_segregations(self) -> Generator:
        params = {"id": ID_MUNICIPAL_WASTE_SEGREGATION, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_trees(self) -> Generator:
        params = {"id": ID_TREES, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_groups_of_trees(self) -> Generator:
        params = {"id": ID_GROUPS_OF_TREES, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_forests(self) -> Generator:
        params = {"id": ID_FORESTS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_groups_of_shrubs(self) -> Generator:
        params = {"id": ID_GROUPS_OF_SHRUBS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_shrubs(self) -> Generator:
        params = {"id": ID_SHRUBS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_internet_access(self) -> Generator:
        params = {"id": ID_INTERNET_ACCESS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_purpose_of_computers(self) -> Generator:
        params = {"id": ID_PURPOSE_OF_COMPUTERS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_general_overview_of_schools(self) -> Generator:
        params = {"id": ID_GENERAL_OVERVIEW_OF_SCHOOLS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_educational_institutions(self) -> Generator:
        params = {"id": ID_EDUCATIONAL_INSTITUTIONS, "limit": MAX_LIMIT}
        return self._paginate_with_offset(ENDPOINT_DATASTORE, params, {}, MAX_LIMIT)

    def get_bus_stops(self):
        return self.get_endpoint(GET_BUS, ID_BUS_STOPS)

    def _paginate_with_offset(self, endpoint: str, params: Dict, headers: Dict, limit: int) -> Generator:
        has_next = True
        offset = 0
        while has_next:
            params["offset"] = offset
            page = self.get_page(endpoint, params, headers)
            offset += limit
            yield page.get("result").get("records")
            if offset >= page.get("result").get("total"):
                has_next = False

    def get_page(self, endpoint: str, params: Dict, headers: Dict) -> Dict:
        try:
            return self.get(endpoint_path=endpoint, params=params, headers=headers)  # noqa does return dict
        except HTTPError as http_err:
            raise WarsawDataClientException(http_err) from http_err

    def test_token(self) -> bool:
        return True
