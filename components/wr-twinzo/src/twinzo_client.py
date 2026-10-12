from keboola.http_client import HttpClient
import json
import csv
import logging

from requests.exceptions import ConnectionError, HTTPError


class TwinzoClientException(Exception):
    pass


def str2bool(string_, default='raise'):
    """
    Convert a string to a bool.

    Parameters
    ----------
    string_ : str
    default : {'raise', False}
        Default behaviour if none of the "true" strings is detected.

    Returns
    -------
    boolean : bool
    """
    true = ['true', 't', '1', 'y', 'yes', 'enabled', 'enable', 'on']
    false = ['false', 'f', '0', 'n', 'no', 'disabled', 'disable', 'off']
    if string_.lower() in true:
        return True
    elif string_.lower() in false or (not default):
        return False
    else:
        raise ValueError('The value \'{}\' cannot be mapped to boolean.'
                         .format(string_))


class TwinzoClient(HttpClient):

    def __init__(self, base_url, api_key, client, login, password):
        self.api_key = api_key
        self.client = client
        self.login = login
        self.password = password
        self.branch_guid = None
        self.client_guid = None
        default_header = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        super().__init__(base_url=base_url, default_http_header=default_header)
        self.auth()

    def auth(self):
        payload = {
            "Client": self.client,
            "Login": self.login,
            "Password": self.password
        }
        try:
            r = self.post("v3.0/Authorization/Authenticate", json=payload)
        except HTTPError as e:
            raise TwinzoClientException("Cannot authenticate, please check credentials and API key.") from e
        self.branch_guid = r.get("Branch")
        self.client_guid = r.get("Client")

    @staticmethod
    def _get_distinct_sensors(table):
        sensors = []
        with open(table.full_path, 'r', encoding='utf-8') as t:
            reader = csv.DictReader(t)
            for row in reader:
                if row["login"] not in sensors:
                    sensors.append(row["login"])
        logging.info(f"Component will process {len(sensors)} sensors.")
        return sensors

    def _get_existing_sensors(self):
        existing_sensors = []
        headers = {
            "Client": self.client_guid,
            "Branch": self.branch_guid,
            "Api-key": self.api_key
        }
        try:
            r = self.get_raw("v3.0/sensors", headers=headers)
        except ConnectionError as e:
            raise TwinzoClientException(f"Connection failed when trying to list existing sensors, "
                                        f"Error: {r.json()}") from e

        parsed_response = r.json()
        for item in parsed_response:
            if item.get("Login") not in existing_sensors:
                existing_sensors.append(item.get("Login"))

        return existing_sensors

    def _create_unexisting_sensors(self, sensors, existing_sensors):
        unexisting_sensors = [sensor for sensor in sensors if sensor not in existing_sensors]
        headers = {
            "Client": self.client_guid,
            "Branch": self.branch_guid,
            "Api-key": self.api_key
        }
        if unexisting_sensors:
            logging.info(f"Component found {len(unexisting_sensors)} sensors that do not exist in Twinzo database. "
                         f"Component will try to create these before sending new data.")
            for sensor in unexisting_sensors:
                data = {
                    "Login": sensor,
                    "Title": sensor
                }
                data = json.dumps(data)
                try:
                    r = self.post("v3.0/sensors", data=data, headers=headers)
                except ConnectionError as e:
                    raise TwinzoClientException(f"Connection failed when trying to list existing sensors, "
                                                f"Error: {r.json()}") from e
            logging.info(f"Component successfully created following sensors: {unexisting_sensors}")

    def post_sensor_data(self, table):
        sensors = self._get_distinct_sensors(table)
        existing_sensors = self._get_existing_sensors()
        self._create_unexisting_sensors(sensors, existing_sensors)

        for sensor in sensors:
            logging.info(f"Processing sensor: {sensor}")
            record_array = []
            d = {
                "Login": str(sensor)
            }
            with open(table.full_path, 'r', encoding='utf-8') as t:
                reader = csv.DictReader(t)
                for row in reader:
                    if row["login"] == sensor:
                        record = {
                            "Timestamp": int(row["timestamp"]),
                            "Quantity": str(row["quantity"]),
                            "Value": row["value"],
                            "Unit": str(row["unit"]),
                            "DataType": str(row["datatype"]),
                            "ValueOK": str2bool(row["value_ok"])
                        }
                        record_array.append(record)
            d["SensorData"] = record_array
            data = json.dumps([d])
            headers = {
                "Client": self.client_guid,
                "Branch": self.branch_guid,
                "Api-key": self.api_key
            }
            r = None
            try:
                r = self.post("v3.0/sensors/batch", data=data, headers=headers)
                print(data)
            except ConnectionError as e:
                raise TwinzoClientException(f"Connection failed when trying to send sensors data, "
                                            f"Error: {r.json()}") from e
            except HTTPError as e:
                raise TwinzoClientException(f"Client failed to upload data {data}, with response: {r}") from e

    def post_devices(self, id, mac, branchid, sectorid, title, note, x, y, appversion, ismoving, fallstatus, battery,
                     devicetypeid, login, position, geofence, geofencerange):
        d = [{
            "Id": int(id),
            "Mac": str(mac),
            "BranchId": int(branchid),
            "SectorId": int(sectorid),
            "Title": str(title),
            "Note": str(note),
            "X": float(x),
            "Y": float(y),
            "AppVersion": str(appversion),
            "IsMoving": str2bool(ismoving),
            "FallStatus": str(fallstatus),
            "Battery": int(battery),
            "DeviceTypeId": int(devicetypeid),
            "Login": str(login),
            "Position": str2bool(position),
            "Geofence": str2bool(geofence),
            "GeofenceRange": int(geofencerange)
        }]
        data = json.dumps(d)
        headers = {
            "Client": self.client_guid,
            "Branch": self.branch_guid,
            "Api-key": self.api_key
        }

        try:
            r = self.post("v3.0/sensors/devices", data=data, headers=headers)
        except ConnectionError as e:
            raise TwinzoClientException("Connection failed when trying to send sensors data") from e

        try:
            r.raise_for_status()
        except HTTPError as e:
            raise TwinzoClientException(f"Bad Request encountered when trying to register device: {r.text}") from e
