import pickle
from pathlib import Path

import xmltodict
from keboola.component import UserException
from keboola.http_client import HttpClient

BASE_URL = 'https://mib.fusionapi.traveltek.net/'


class MiBookClient(HttpClient):

    def __init__(self,
                 username: str,
                 password: str,
                 base_url: str = BASE_URL
                 ):
        super().__init__(base_url=base_url)
        self.username = username
        self._password = password

    def _build_request(self, method_name: str, site_name: str = 'www.mibook.co.uk',
                       additional_parameters: str = '') -> str:
        """

        Args:
            method_name:
            site_name:
            additional_parameters: anything additonal in method, e.g. startdate="{start_date}" enddate="{end_date}"

        Returns:

        """
        request_str = (f'<?xml version="1.0"?><request><auth username="{self.username}" password="{self._password}" />'
                       f'<method action="{method_name}" sitename="{site_name}" {additional_parameters}/></request>')
        return request_str

    def _handle_response(self, response: dict):
        if response.get("response", {}).get('success') == "N":
            raise UserException(f"The request failed: {response.get('response', {}).get('errors')} ")

    def get_bookings(self,
                     start_date: str,
                     end_date: str,
                     sample_data: bool = False) -> list[dict]:
        """
                Retrieve bookings for specified date, save them to separate csv and return list of booking IDs
        """
        additional_parameters = ''
        if start_date:
            additional_parameters += f' startdate="{start_date}"'
        if end_date:
            additional_parameters += f' enddate="{end_date}"'

        request_str = self._build_request('getbookings', additional_parameters=additional_parameters)

        parameters = {"xml": request_str}
        if not sample_data:
            response = self.get_raw('0.9/interface.pl', params=parameters)
        else:
            with open(Path(__file__).parent.joinpath('response_bookings.pkl'), 'rb') as file:
                response = pickle.load(file)

        dict_data = xmltodict.parse(response.content)

        response = self._cleanup_xml_response(dict_data)
        self._handle_response(response)
        booking_data = response.get("response", {}).get("results", {}).get("bookings", [])
        if isinstance(booking_data, dict):
            booking_data = [booking_data]
        return booking_data

    def get_booking_details(self,
                            booking_id: str, sample_data: bool = False) -> list[dict]:
        """
                    Retrieve details of booking for a given booking ID and it to the given tables.
        """

        additional_parameters = f'bookingid="{booking_id}"'
        request_str = self._build_request('getportfolio', additional_parameters=additional_parameters)
        parameters = {"xml": request_str}
        if not sample_data:
            response = self.get_raw('finance/0.9/interface.pl', params=parameters)
        else:
            with open(Path(__file__).parent.joinpath('response.pkl'), 'rb') as file:
                response = pickle.load(file)

        data_details_dict = xmltodict.parse(response.content)

        data_details_dict_replaced = self._remove_nulls(data_details_dict)

        booking_elements_details = data_details_dict_replaced.get("response", {}).get("results", {}).get(
            "bookingdetails", {})

        if not booking_elements_details:
            return []

        booking_elements_details['costing'] = booking_elements_details.pop('costings', {})['costing']
        booking_elements_details['element'] = booking_elements_details.pop('elements', {})['element']

        booking_elements_details = self._cleanup_xml_response(booking_elements_details)
        # flatten structures
        elements_parsed = {}
        for element in booking_elements_details.pop('element', {}):
            if not isinstance(element, dict):
                continue
            for key, value in element.items():
                if isinstance(value, dict):
                    elements_parsed[f"element_{key}"] = value
        booking_elements_details.update(elements_parsed)

        pricing = {}
        for key, value in booking_elements_details.pop('elementpricing', {}).items():
            if isinstance(value, dict) or isinstance(value, list):
                pricing[f"elementpricing_{key}"] = value
        booking_elements_details.update(pricing)

        return booking_elements_details

    def _cleanup_xml_response(self, input_data):
        """
        Removes attribute prefixes, converts empty dict to null.
        Args:
            input_data:

        Returns:

        """
        if isinstance(input_data, dict):
            new_dict = {}
            for key, value in input_data.items():
                new_key = key.replace('@', '')
                new_dict[new_key] = self._cleanup_xml_response(value)
            # convert empty dict values to None
            if not new_dict:
                new_dict = None
            return new_dict
        elif isinstance(input_data, list):
            new_list = []
            for item in input_data:
                new_list.append(self._cleanup_xml_response(item))
            return new_list
        else:
            return input_data

    def _remove_nulls(self, input_data):
        if isinstance(input_data, dict):
            return {key: self._remove_nulls(value) if value is not None and value != "" else {} for key, value in
                    input_data.items()}
        elif isinstance(input_data, list):
            return [self._remove_nulls(item) if item is not None and item != "" else {} for item in input_data]
        else:
            return input_data
