import logging
import datetime
from collections.abc import Iterator
from typing import Dict, Optional
from requests.exceptions import HTTPError
from ratelimit import limits, sleep_and_retry

from keboola.component import UserException
from keboola.http_client import HttpClient

ORDERS_PAGE_SIZE = 100
ORDERS_BATCH_SIZE = 1000
MAX_CONFLICT_RETRIES = 3


def _format_toast_datetime(dt: datetime.datetime) -> str:
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.UTC).replace(tzinfo=None)
    return dt.isoformat(timespec="milliseconds") + "+0000"


def _parse_http_error(e) -> str:
    try:
        body = e.response.json()
        message = body.get("message", str(e))
        code = body.get("code")
        request_id = body.get("requestId")
        code_part = f"[code={code}] " if code is not None else ""
        request_id_part = f" (requestId={request_id})" if request_id else ""
        return f"{code_part}{message}{request_id_part}"
    except Exception:
        return e.response.text or str(e)


class ToastClient(HttpClient):

    def __init__(self, client_id, client_secret, url):
        super().__init__(url)

        self.access_token = self.get_token(client_id, client_secret)
        self.update_auth_header({"Authorization": f'Bearer {self.access_token}'})

    # API rate limits: https://doc.toasttab.com/doc/devguide/apiRateLimiting.html
    @sleep_and_retry
    @limits(calls=20, period=1)
    @sleep_and_retry
    @limits(calls=10_000, period=900)
    def request(self, method, endpoint_path, **kwargs):
        logging.debug(f"Requesting {method}, {endpoint_path}")
        return self._request_raw(method, endpoint_path, **kwargs)

    def get_token(self, client_id, client_secret):
        headers = {"Content-Type": "application/json"}
        payload = {"clientId": client_id, "clientSecret": client_secret, "userAccessType": "TOAST_MACHINE_CLIENT"}

        refresh_rsp = self.request("POST", "authentication/v1/authentication/login", headers=headers, json=payload)

        if refresh_rsp.status_code == 200:
            logging.info("Successfully refreshed access token.")
            return refresh_rsp.json()['token']['accessToken']

        else:
            raise UserException(f"Could not refresh access token. "
                                f"Received: {refresh_rsp.status_code} - {refresh_rsp.json()}.")

    def list_restaurants(self) -> list[Dict]:
        """
        List all orders
        """

        try:
            response = self.request("GET", "partners/v1/restaurants")
            response.raise_for_status()

        except HTTPError as e:
            raise UserException(f"Error while listing restaurants: {_parse_http_error(e)}")

        return response.json()

    def list_restaurants_in_group(self, restaurant_id: str, restaurant_group_id: str) -> list[str]:
        """
        List all orders
        """
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})

        try:
            response = self.request("GET", endpoint_path=f"/restaurants/v1/groups/{restaurant_group_id}/restaurants")
            response.raise_for_status()

        except HTTPError as e:
            raise UserException(f"Error while listing orders: {_parse_http_error(e)}")

        return [str(r['guid']) for r in response if 'guid' in r]

    def get_restaurant_configuration(self, restaurant_id: str) -> Dict:
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})

        try:
            response = self.request("GET", endpoint_path=f"restaurants/v1/restaurants/{restaurant_id}")
            response.raise_for_status()

        except HTTPError as e:
            raise UserException(f"Error while listing restaurant details: {_parse_http_error(e)}")

        return response.json()

    def list_orders(self, restaurant_id: str, date_from: datetime, date_to: datetime) -> Iterator[list[Dict]]:
        """
        List all orders
        """
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})
        batch = []
        page = 1
        while True:
            query = {
                "endDate": date_to.isoformat(timespec="milliseconds") + '+0000',
                "page": page,
                "pageSize": ORDERS_PAGE_SIZE,
                "startDate": date_from.isoformat(timespec="milliseconds") + '+0000'
            }

            try:

                response = self.request("GET", endpoint_path='orders/v2/ordersBulk', params=query)
                response.raise_for_status()

            except HTTPError as e:
                raise UserException(f"Error while listing orders: {_parse_http_error(e)}")

            if not response.json():
                break

            batch.extend(response.json())

            if page % (ORDERS_BATCH_SIZE/ORDERS_PAGE_SIZE) == 0:
                yield batch
                batch = []

            page += 1

        if batch:
            yield batch

    def _get_paginated(
        self,
        restaurant_id: str,
        endpoint_path: str,
        resource_name: str,
        params: Optional[Dict] = None,
        max_conflict_retries: int = MAX_CONFLICT_RETRIES,
    ) -> list[Dict]:
        """
        Fetch all pages from a Toast list endpoint using Toast-Next-Page-Token pagination.
        Restarts from page 1 without pageToken on HTTP 409 up to max_conflict_retries times.
        """
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})
        base_params = dict(params) if params else {}
        conflict_retries = 0

        while True:
            items: list[Dict] = []
            page = 1
            page_token: Optional[str] = None
            restart = False

            while True:
                request_params = dict(base_params)
                if page_token is not None:
                    request_params["pageToken"] = page_token

                try:
                    response = self.request("GET", endpoint_path, params=request_params or None)
                    if response.status_code == 409:
                        if conflict_retries < max_conflict_retries:
                            conflict_retries += 1
                            logging.warning(
                                f"Received HTTP 409 while paging {resource_name} for restaurant {restaurant_id} "
                                f"on page {page}; restarting from page 1 "
                                f"(retry {conflict_retries}/{max_conflict_retries})."
                            )
                            restart = True
                            break
                        response.raise_for_status()
                    response.raise_for_status()
                except HTTPError as e:
                    raise UserException(f"Error while getting {resource_name}: {_parse_http_error(e)}")

                page_items = response.json()
                items.extend(page_items)
                logging.info(
                    f"Fetched page {page} of {resource_name} for restaurant {restaurant_id}: "
                    f"{len(page_items)} items"
                )

                next_token = (response.headers.get("Toast-Next-Page-Token") or "").strip()
                if not next_token:
                    break

                page_token = next_token
                page += 1

            if not restart:
                logging.info(
                    f"Fetched {len(items)} {resource_name} total for restaurant {restaurant_id} "
                    f"across {page} page(s)"
                )
                return items

    def dining_options(self, restaurant_id: str) -> list[Dict]:
        """
        List all dining options
        """
        return self._get_paginated(restaurant_id, "config/v2/diningOptions", "dining options")

    def menus(self, restaurant_id: str) -> list[Dict]:
        """
        List all menus
        """
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})

        try:
            response = self.request("GET", "menus/v2/menus")
            response.raise_for_status()

        except HTTPError as e:
            raise UserException(f"Error while getting menus: {_parse_http_error(e)}")

        data = response.json()
        return data.get("menus", [])

    def employees(self, restaurant_id: str) -> list[Dict]:
        """
        List all employees
        """
        return self._get_paginated(restaurant_id, "labor/v1/employees", "employees")

    def list_payment_ids(self, restaurant_id: str, business_date: str) -> list[str]:
        """
        List payment GUIDs for a given business date (format: yyyyMMdd)
        """
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})

        try:
            response = self.request("GET", "orders/v2/payments", params={"paidBusinessDate": business_date})
            response.raise_for_status()

        except HTTPError as e:
            raise UserException(f"Error while listing payment IDs: {_parse_http_error(e)}")

        return response.json()

    def get_payment(self, restaurant_id: str, payment_guid: str) -> Dict:
        """
        Get detailed payment information by GUID
        """
        self.update_auth_header({"Toast-Restaurant-External-ID": restaurant_id})

        try:
            response = self.request("GET", f"orders/v2/payments/{payment_guid}")
            response.raise_for_status()

        except HTTPError as e:
            raise UserException(f"Error while getting payment {payment_guid}: {_parse_http_error(e)}")

        return response.json()

    def time_entries(self, restaurant_id: str, date_from: datetime, date_to: datetime) -> list[Dict]:
        """
        List time entries for a given date range
        """
        params = {
            "startDate": _format_toast_datetime(date_from),
            "endDate": _format_toast_datetime(date_to)
        }
        return self._get_paginated(restaurant_id, "labor/v1/timeEntries", "time entries", params=params)

    def jobs(self, restaurant_id: str) -> list[Dict]:
        """
        List all jobs for a restaurant
        """
        return self._get_paginated(restaurant_id, "labor/v1/jobs", "jobs")

    def break_types(self, restaurant_id: str) -> list[Dict]:
        """
        List all break types for a restaurant
        """
        return self._get_paginated(restaurant_id, "config/v2/breakTypes", "break types")

    def sales_categories(self, restaurant_id: str) -> list[Dict]:
        """
        List all sales categories for a restaurant
        """
        return self._get_paginated(restaurant_id, "config/v2/salesCategories", "sales categories")

    def void_reasons(self, restaurant_id: str) -> list[Dict]:
        """
        List all void reasons for a restaurant
        """
        return self._get_paginated(restaurant_id, "config/v2/voidReasons", "void reasons")

    def menu_items(self, restaurant_id: str) -> list[Dict]:
        """
        List all menu items and modifiers for a restaurant
        """
        return self._get_paginated(restaurant_id, "config/v2/menuItems", "menu items")
