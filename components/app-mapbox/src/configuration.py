import dataclasses
import json
from dataclasses import dataclass, field
from typing import List
from enum import Enum

import dataconf

from pyhocon.config_tree import ConfigTree


class ConfigurationBase:
    @staticmethod
    def _convert_private_value(value: str):
        return value.replace('"#', '"pswd_')

    @staticmethod
    def _convert_private_value_inv(value: str):
        if value and value.startswith("pswd_"):
            return value.replace("pswd_", "#", 1)
        else:
            return value

    @classmethod
    def load_from_dict(cls, configuration: dict):
        """
        Initialize the configuration dataclass object from dictionary.
        Args:
            configuration: Dictionary loaded from json configuration.

        Returns:

        """
        json_conf = json.dumps(configuration)
        json_conf = ConfigurationBase._convert_private_value(json_conf)
        return dataconf.loads(json_conf, cls, ignore_unexpected=True)

    @classmethod
    def get_dataclass_required_parameters(cls) -> List[str]:
        """
        Return list of required parameters based on the dataclass definition (no default value)
        Returns: List[str]

        """
        return [cls._convert_private_value_inv(f.name)
                for f in dataclasses.fields(cls)
                if f.default == dataclasses.MISSING
                and f.default_factory == dataclasses.MISSING
                ]


@dataclass
class Credentials(ConfigurationBase):
    pswd_api_token: str = ""


@dataclass
class Coordinates(ConfigurationBase):
    latitude_column: str = ""
    longitude_column: str = ""


@dataclass
class IsochroneParameters(ConfigurationBase):
    polygons: bool = True
    generalize: int = 50
    contours_type: str = ""
    contours_value: str = ""


@dataclass
class MatrixParameters(ConfigurationBase):
    annotations: List[str] = field(default_factory=list)


@dataclass
class DestinationCoordinates(ConfigurationBase):
    destination_coordinates_column: str = ""


@dataclass
class Destination(ConfigurationBase):
    table_name: str = ""


class Endpoint(str, Enum):
    ISOCHRONE = "isochrone"
    DIRECTIONS_MATRIX = "directions-matrix"


class RoutingProfile(str, Enum):
    DRIVING = "driving"
    WALKING = "walking"
    CYCLING = "cycling"


@dataclass
class Configuration(ConfigurationBase):
    credentials: Credentials
    endpoint: Endpoint
    routing_profile: RoutingProfile
    coordinates: Coordinates
    destination: Destination = field(default_factory=lambda: ConfigTree({}))
    isochrone_parameters: IsochroneParameters = field(default_factory=lambda: ConfigTree({}))
    destination_coordinates: DestinationCoordinates = field(default_factory=lambda: ConfigTree({}))
    matrix_parameters: MatrixParameters = field(default_factory=lambda: ConfigTree({}))
