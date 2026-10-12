import logging
import re
from datetime import datetime, timezone
from enum import Enum, unique
from itertools import chain
from typing import Iterable, Iterator, Optional

from dateparser import parse
from keboola.component.base import ComponentBase, sync_action
from keboola.component.exceptions import UserException

from client import BigCommerceClient
from data_processing import create_table

# Global config keys:
KEY_DEBUG = "debug"
KEY_API_PATH = "api_path"
KEY_ACCESS_TOKEN = "#access_token"

# Row config keys:
KEY_ENDPOINTS = "endpoints"
KEY_SYNC_OPTIONS = "sync_options"
KEY_DESTINATION = "destination"

# Destination config dict params:
KEY_LOAD_TYPE = "load_type"

# Sync options config dict params:
KEY_DATE_FROM = "date_from"
KEY_DATE_TO = "date_to"

# Config dict constants:
VAL_LAST_RUN = "last run"
VAL_NONE = "none"

# State keys:
KEY_LAST_RUN_DATETIME = "last_run_downloaded_data_up_to_datetime"


# Row config enums:
@unique
class LoadType(Enum):
    FULL = "full_load"
    INCREMENTAL = "incremental_load"


@unique
class Endpoints(Enum):
    BRANDS = "brands"
    CUSTOMERS = "customers"
    ORDERS = "orders"
    PRODUCTS = "products"


# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = (KEY_ACCESS_TOKEN, KEY_API_PATH, KEY_ENDPOINTS, KEY_DESTINATION)
REQUIRED_IMAGE_PARS = []

# Other constants:
SYNC_OPTIONS_NEEDED_ENDPOINTS = (Endpoints.CUSTOMERS, Endpoints.ORDERS, Endpoints.PRODUCTS)
API_PATH_RE = re.compile(r"^https:\/\/api\.bigcommerce\.com\/stores\/(\w+)(\/(v\d)\/?)?$")


class BigCommerceExtractor(ComponentBase):
    """
        Extends base class for general Python components. Initializes the CommonInterface
        and performs configuration validation.

        For easier debugging the data folder is picked up by default from `../data` path,
        relative to working directory.

        If `debug` parameter is present in the `config.json`, the default logger is set to verbose DEBUG mode.
    """

    def __init__(self,
                 data_path_override: Optional[str] = None,
                 required_parameters: Optional[list] = None,
                 required_image_parameters: Optional[list] = None):
        super().__init__(data_path_override, required_parameters, required_image_parameters)

        params: dict = self.configuration.parameters

        self.debug = bool(params.get(KEY_DEBUG))

        access_token: str = params[KEY_ACCESS_TOKEN]
        api_path: str = params[KEY_API_PATH]
        api_path_match = API_PATH_RE.match(api_path)
        if api_path_match:
            store_hash: str = api_path_match.group(1)
        else:
            raise UserException(
                "Invalid API Path provided. It must look like \"https://api.bigcommerce.com/stores/123example/v2\".")
        self.client = BigCommerceClient(access_token=access_token, store_hash=store_hash)

        self.endpoints: Endpoints
        self.incremental: bool
        self.sync_options: Optional[dict] = None

        self.tmp_state = self.get_state_file()

    def run(self):
        """
        Main execution code
        """
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self._init_parameters()
        if self.sync_options:
            min_date_modified, max_date_modified = self.handle_sync_options(self.sync_options)
        elif self.endpoints in SYNC_OPTIONS_NEEDED_ENDPOINTS:
            raise UserException("Sync Options must be defined.")

        self.client.test_connection()
        if self.endpoints is Endpoints.ORDERS:
            order_ids = self.extract_orders_and_return_ids(min_date_modified=min_date_modified,
                                                           max_date_modified=max_date_modified)
            self.extract_order_products(order_ids)
        elif self.endpoints is Endpoints.CUSTOMERS:
            self.extract_customers(min_date_modified=min_date_modified, max_date_modified=max_date_modified)
        elif self.endpoints is Endpoints.PRODUCTS:
            self.extract_products(min_date_modified=min_date_modified, max_date_modified=max_date_modified)
        elif self.endpoints is Endpoints.BRANDS:
            self.extract_brands()
        else:
            raise Exception("Unexpected execution branch.")

        if self.tmp_state:
            self.write_state_file(self.tmp_state)

    def _init_parameters(self):
        params = self.configuration.parameters
        self.endpoints = Endpoints(params[KEY_ENDPOINTS])
        self.incremental = LoadType(params[KEY_DESTINATION][KEY_LOAD_TYPE]) is LoadType.INCREMENTAL
        self.sync_options: Optional[dict] = params.get(KEY_SYNC_OPTIONS)

    @sync_action('testConnection')
    def _test_connection_action(self):
        """
        Sync action triggered from the UI
        Returns:

        """
        self.validate_configuration_parameters([KEY_API_PATH, KEY_ACCESS_TOKEN])

        self.client.test_connection()

    def handle_sync_options(self, sync_options: dict):
        last_run_datetime_str: Optional[str] = self.tmp_state.get(KEY_LAST_RUN_DATETIME, VAL_NONE)
        date_from: str = sync_options[KEY_DATE_FROM]
        date_to: str = sync_options[KEY_DATE_TO]
        if date_from == VAL_LAST_RUN:
            date_from = last_run_datetime_str

        if date_from != VAL_NONE:
            min_date_modified = parse(date_from)
            if not min_date_modified:
                raise UserException(f"Date From parameter could not be parsed: '{date_from}' "
                                    "Please check the syntax.")
        else:
            min_date_modified = None

        if date_to != VAL_NONE:
            max_date_modified = parse(date_to)
            if not max_date_modified:
                raise UserException(f"Date To parameter could not be parsed: '{date_to}' "
                                    "Please check the syntax.")
        else:
            max_date_modified = None

        self.tmp_state[KEY_LAST_RUN_DATETIME] = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
        return min_date_modified, max_date_modified

    def extract_orders_and_return_ids(self,
                                      min_date_modified: Optional[datetime] = None,
                                      max_date_modified: Optional[datetime] = None) -> Iterator[int]:
        orders = self.client.get_orders(min_date_modified=min_date_modified, max_date_modified=max_date_modified)
        orders_table = create_table(records=orders, table_name="orders", primary_key=["id"])
        orders_table.save_as_csv_with_manifest(self, incremental=self.incremental, include_csv_header=self.debug)
        return (order["id"] for order in orders_table.get_refreshed_records_iterator())

    def extract_order_products(self, order_ids: Iterable[int]):
        order_ids = list(order_ids)
        order_products = chain.from_iterable(self.client.get_order_products(order_id) for order_id in order_ids)
        order_products_table = create_table(records=order_products,
                                            table_name="order_products",
                                            primary_key=["id", "order_id"],
                                            delete_where_spec={
                                                "column": "order_id",
                                                "operator": "eq",
                                                "values": order_ids
                                            })
        order_products_table.save_as_csv_with_manifest(self,
                                                       incremental=self.incremental,
                                                       include_csv_header=self.debug)

    def extract_customers(self,
                          min_date_modified: Optional[datetime] = None,
                          max_date_modified: Optional[datetime] = None):
        customers = self.client.get_customers(min_date_modified=min_date_modified, max_date_modified=max_date_modified)
        customers_table = create_table(records=customers, table_name="customers", primary_key=["id"])
        customers_table.save_as_csv_with_manifest(self, incremental=self.incremental, include_csv_header=self.debug)

    def extract_products(self,
                         min_date_modified: Optional[datetime] = None,
                         max_date_modified: Optional[datetime] = None):
        products = self.client.get_products(min_date_modified=min_date_modified, max_date_modified=max_date_modified)
        products_table = create_table(records=products, table_name="products", primary_key=["id"])
        products_table.save_as_csv_with_manifest(self, incremental=self.incremental, include_csv_header=self.debug)

    def extract_brands(self):
        brands = self.client.get_brands()
        brands_table = create_table(records=brands, table_name="brands", primary_key=["id"])
        brands_table.save_as_csv_with_manifest(self, incremental=self.incremental, include_csv_header=self.debug)


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = BigCommerceExtractor()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
