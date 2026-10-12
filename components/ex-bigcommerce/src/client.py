import logging
from datetime import datetime
from typing import Iterator, Optional, Dict
import backoff

from keboola.component import UserException
from keboola.http_client.http import HttpClient
from requests import HTTPError


BASE_URL = "https://api.bigcommerce.com/stores"

DEFAULT_HTTP_HEADER = {"Content-Type": "application/json", "Accept": "application/json"}

DEFAULT_PAGE_SIZE = 250

ENDPOINT_ORDERS = "v2/orders"
ENDPOINT_CUSTOMERS = "v3/customers"
ENDPOINT_BRANDS = "v3/catalog/brands"
ENDPOINT_PRODUCTS = "v3/catalog/products"


def auth_header(access_token: str):
    return {'X-Auth-Token': access_token}


class BigCommerceClient(HttpClient):
    def __init__(self, access_token: str, store_hash: str) -> None:
        self.access_token = access_token
        self.store_hash = store_hash
        base_url = f"{BASE_URL}/{self.store_hash}"
        super().__init__(base_url, auth_header=auth_header(self.access_token), default_http_header=DEFAULT_HTTP_HEADER)

    def test_connection(self):
        """
        Test connection / authorization.
        Raises UserException when invalid.
        Returns:
        """
        # adjust temporarily max retries
        orig_retries = self.max_retries
        self.max_retries = 1
        try:
            list(self.get_brands(limit=1, test_run=True))
            list(self.get_orders(limit=1, test_run=True))
            list(self.get_customers(limit=1, test_run=True))
            list(self.get_products(limit=1, test_run=True))
            self.max_retries = orig_retries
        except UserException as e:
            raise e

    def _handle_pagination(self,
                           endpoint_path: str,
                           limit: int,
                           page: Optional[int] = None,
                           params: dict = None,
                           test_run: bool = False,
                           **kwargs) -> Iterator[dict] | dict:
        """
        If start is set (not None), returns the raw response JSON as Dict,
        otherwise returns iterator over all elements.

        Args:
            endpoint_path:
            limit:
            page:
            params:
            test_run: Only one page returned if true
            **kwargs:

        Returns:

        """
        if params is None:
            params = dict()
        assert limit > 0
        if not test_run:
            logging.info(f"Downloading data from API endpoint: {endpoint_path.split('?')[0]}")
        params["limit"] = limit
        if isinstance(page, int):
            assert page > 0
            params["page"] = page
            return self.get(params=params, **kwargs)
        params["page"] = 1

        def generator():
            total_elements_downloaded = 0
            all_pages_handled = False
            while not all_pages_handled:
                response = self._get_handle_error(endpoint_path=endpoint_path, params=params, **kwargs)
                response.raise_for_status()
                next_page: dict | list = response.json() if response.text else []
                if isinstance(next_page, dict):
                    elements: list[dict] = next_page["data"]
                    paging_info: dict[str, int | dict[str, str]] = next_page["meta"]["pagination"]
                    total_elements: int = paging_info.get("total")
                elif isinstance(next_page, list):
                    elements: list[dict] = next_page
                    total_elements = None
                else:
                    raise Exception("Unexpected request result")
                yield from elements
                actual_page_size = len(elements)

                if not test_run:
                    logging.info(
                        f"Dowloaded elements {total_elements_downloaded} "
                        f"to {total_elements_downloaded + actual_page_size}."
                    )
                total_elements_downloaded += actual_page_size
                if total_elements:
                    remaining_elements = total_elements - total_elements_downloaded
                    if remaining_elements and not test_run:
                        logging.info(f"{remaining_elements} remaining.")
                all_pages_handled = bool((total_elements and total_elements_downloaded >= total_elements) or
                                         (not total_elements and actual_page_size < limit) or test_run)
                params["page"] += 1

        return generator()

    @backoff.on_exception(backoff.expo, (HTTPError, ConnectionError), max_tries=5)
    def _get_handle_error(self, endpoint_path: Optional[str] = None, params: Dict = None, **kwargs):
        """
        Get request and handle errors.
        Args:
            endpoint_path:
            params:
            **kwargs:

        Returns: requests.Response
        """
        response = self.get_raw(endpoint_path=endpoint_path, params=params, **kwargs)
        try:
            response.raise_for_status()
            return response
        except HTTPError as e:
            if response.status_code == 401:
                raise UserException("Unauthorized, please check your API token or allowed scopes.") from e
            elif response.status_code == 404:
                raise UserException("The URL is invalid. Please check the API Path.") from e
            else:
                raise e
        except ConnectionError as e:
            raise UserException("Error connecting to server after 5 retries.") from e

    def get_orders(self,
                   min_date_modified: Optional[datetime] = None,
                   max_date_modified: Optional[datetime] = None,
                   limit: int = DEFAULT_PAGE_SIZE,
                   page: Optional[int] = None,
                   test_run: bool = False):
        params = {}
        if min_date_modified:
            params["min_date_modified"] = min_date_modified.isoformat(timespec="milliseconds")
        if max_date_modified:
            params["max_date_modified"] = max_date_modified.isoformat(timespec="milliseconds")
        return self._handle_pagination(endpoint_path=ENDPOINT_ORDERS, limit=limit, page=page, params=params,
                                       test_run=test_run)

    def get_order_products(self, order_id: int, limit: int = DEFAULT_PAGE_SIZE, page: Optional[int] = None,
                           test_run: bool = False):
        endpoint_path = f"{ENDPOINT_ORDERS}/{order_id}/products"
        return self._handle_pagination(endpoint_path=endpoint_path, limit=limit, page=page, test_run=test_run)

    def get_customers(self,
                      min_date_modified: Optional[datetime] = None,
                      max_date_modified: Optional[datetime] = None,
                      limit: int = DEFAULT_PAGE_SIZE,
                      page: Optional[int] = None,
                      test_run: bool = False):
        params = {}
        if min_date_modified:
            params["date_modified:min"] = min_date_modified.isoformat(timespec="milliseconds")
        if max_date_modified:
            params["date_modified:max"] = max_date_modified.isoformat(timespec="milliseconds")
        return self._handle_pagination(endpoint_path=ENDPOINT_CUSTOMERS, limit=limit, page=page, params=params,
                                       test_run=test_run)

    def get_products(self,
                     min_date_modified: Optional[datetime] = None,
                     max_date_modified: Optional[datetime] = None,
                     limit: int = DEFAULT_PAGE_SIZE,
                     page: Optional[int] = None,
                     test_run: bool = False):
        params = {}
        if min_date_modified:
            params["date_modified:min"] = min_date_modified.date().isoformat()
        if max_date_modified:
            params["date_modified:max"] = max_date_modified.date().isoformat()
        return self._handle_pagination(endpoint_path=ENDPOINT_PRODUCTS, limit=limit, page=page, params=params,
                                       test_run=test_run)

    def get_brands(self, limit: int = DEFAULT_PAGE_SIZE, page: Optional[int] = None, test_run: bool = False):
        return self._handle_pagination(endpoint_path=ENDPOINT_BRANDS, limit=limit, page=page, test_run=test_run)
