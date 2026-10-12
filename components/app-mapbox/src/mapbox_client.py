from keboola.component import UserException
from keboola.http_client import HttpClient

from csv import DictReader, DictWriter

from requests.exceptions import HTTPError

BASE_URL = 'https://api.mapbox.com/'


class MapboxClient(HttpClient):

    def __init__(self,
                 api_key: str,
                 base_url: str = BASE_URL
                 ):
        super().__init__(base_url=base_url)
        self._api_key = api_key

    def _build_request(self, mapbox_token, endpoint,
                       routing_profile=None,
                       coordinates=None,
                       contours_type="meters",
                       contours=1000,
                       polygons="true",
                       generalize=50.0,
                       source_coordinates=None,
                       destination_coordinates=None,
                       annotations="duration",
                       base_url=BASE_URL) -> str:
        """

        Args:
            mapbox_token:
            endpoint:
            routing_profile:
            coordinates:
            contours_type:
            contours:
            polygons:
            generalize:
            source_coordinates:
            destination_coordinates:
            annotations:
            base_url:

        Returns:

        """

        if endpoint == "isochrone":
            request_str = f'{base_url}{endpoint}/v1/mapbox/{routing_profile}/{coordinates}?contours_{contours_type}={contours}&generalize={generalize}&polygons={polygons}&access_token={mapbox_token}'  # noqa

        elif endpoint == "directions-matrix":
            request_str = f'{base_url}{endpoint}/v1/mapbox/{routing_profile}/{source_coordinates};{destination_coordinates}?annotations={annotations}&sources=0&access_token={mapbox_token}'  # noqa

        else:
            raise UserException("Invalid endpoint, please select isochrone or directions-matrix")

        return request_str

    def _handle_response(self, response: dict):
        if response.get("response", {}).get('success') == "N":
            raise UserException(f"The request failed: {response.get('response', {}).get('errors')} ")

    def get_isochrone(self,
                      in_file_name: str,
                      out_file_name: str,
                      lat_col: str,
                      long_col: str,
                      routing_profile: str,
                      contours_type: str,
                      contours: str,
                      ) -> None:
        """

        Args:
            in_file_name:
            out_file_name:
            routing_profile:
            contours_type:
            contours:

        Returns:

        """

        contours = contours.split(',')

        with open(in_file_name, newline='') as in_file:
            reader = DictReader(in_file)
            with open(out_file_name, 'w') as out_file:
                out_col_names = reader.fieldnames + ["routing_profile"] + ["res_" + str(x) for x in contours]
                writer = DictWriter(out_file, fieldnames=out_col_names)
                writer.writeheader()

                for row in reader:
                    result_row = row
                    result_row["routing_profile"] = routing_profile
                    for contour in contours:
                        try:
                            response = self.get(
                                self._build_request(self._api_key, endpoint="isochrone",
                                                    routing_profile=routing_profile,
                                                    coordinates=f'{row[long_col]},{row[lat_col]}',
                                                    contours=int(contour),
                                                    contours_type=contours_type))

                            result = response.get("features", {})[0].get("geometry", {}).get("coordinates", {})
                        except HTTPError:
                            result = None

                        result_row["res_" + str(contour)] = result

                    writer.writerow(result_row)

        return

    def get_matrix(self,
                   in_file_name: str,
                   out_file_name: str,
                   lat_col: str,
                   long_col: str,
                   routing_profile: str,
                   destination_coordinates: str,
                   annotations
                   ) -> None:
        """

        Args:
            in_file_name:
            out_file_name:
            lat_col:
            long_col:
            routing_profile:
            destination_coordinates:
            annotations:

        Returns:

        """

        with open(in_file_name, newline='') as in_file:
            reader = DictReader(in_file)
            with open(out_file_name, 'w') as out_file:
                out_col_names = reader.fieldnames + ["routing_profile"] + ["result_" + str(x) for x in annotations]
                writer = DictWriter(out_file, fieldnames=out_col_names)
                writer.writeheader()

                for row in reader:
                    result_row = row
                    result_row["routing_profile"] = routing_profile
                    for annotation in annotations:
                        try:
                            response = self.get(
                                self._build_request(self._api_key, endpoint="directions-matrix",
                                                    routing_profile=routing_profile,
                                                    source_coordinates=f'{row[long_col]},{row[lat_col]}',
                                                    destination_coordinates=row[destination_coordinates],
                                                    annotations=annotation))

                            result = response.get(annotation + "s", {})

                        except HTTPError:
                            result = None

                        result_row["result_" + str(annotation)] = result

                    writer.writerow(result_row)

        return
