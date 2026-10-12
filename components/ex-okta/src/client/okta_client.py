from keboola.http_client import HttpClient

from requests.exceptions import HTTPError
import logging
import collections.abc
import backoff
import time

from .mapping import mapping


class OktaClientError(Exception):
    pass


def flatten_dict(d, parent_key='', sep='_'):
    """
    This function flattens a dictionary of dictionaries into a single level dictionary.
    """
    items = []
    for k, v in d.items():
        new_key = parent_key + sep + k if parent_key else k
        if isinstance(v, collections.abc.MutableMapping):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)


def get_next_url_from_headers(headers):
    link_header = headers.get('link')
    if link_header:
        links = link_header.split(',')
        for link in links:
            parts = link.split(';')
            if len(parts) == 2 and 'rel="next"' in parts[1]:
                url = parts[0].strip()[1:-1]  # remove angle brackets around URL
                return url
    return None


class OktaClient:
    supported_endpoints = ["users", "user_types", "devices"]

    def __init__(self, org_url, token):

        self.date_to = None
        self.date_from = None
        self.base_url = f"https://{org_url}/api/v1"

        default_header = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': f'SSWS {token}'
        }

        self.limit = 250
        self.client = HttpClient(self.base_url, default_http_header=default_header)

    def get_records(self, endpoint, date_from, date_to, search=False):

        self.date_from = date_from
        self.date_to = date_to

        if endpoint not in self.supported_endpoints:
            raise OktaClientError(f"{endpoint} is not a supported endpoint. "
                                  f"Supported endpoints: {self.supported_endpoints}")

        try:
            url = mapping.get(endpoint).get("url")
        except AttributeError:
            raise OktaClientError(f"Endpoint {endpoint} is not supported.")

        logging.info(f"Processing endpoint: {endpoint}")
        for page in self.fetch(url, search):
            for record in page:
                yield flatten_dict(record)

    def build_search_params(self, search):
        params = {}

        if search:
            params = {"search": search}
            logging.info(f"Search enabled: {params}")

        search_filter = ""
        if self.date_from:
            if search:
                search_filter += " and "
            search_filter += f'lastUpdated gt "{self.date_from}"'
        if self.date_to:
            if search_filter or search:
                search_filter += " and "
            search_filter += f'lastUpdated lt "{self.date_to}"'

        if search_filter:
            params["search"] = str(params.get("search", "")) + str(search_filter)

        return params

    @backoff.on_exception(backoff.expo, HTTPError, max_time=60)
    def fetch(self, url, search=False, is_absolute=False) -> dict:
        while True:
            params = self.build_search_params(search) if not is_absolute else {}

            if not is_absolute:
                params["limit"] = self.limit

            r = self.client.get_raw(url, is_absolute_path=is_absolute, params=params)

            try:
                r.raise_for_status()
            except HTTPError as e:
                if e.response.status_code == 429:
                    retry_after = int(e.response.headers.get("Retry-After", 30))
                    logging.warning(f"Received 429 status_code, sleeping for {retry_after} seconds before retrying.")
                    time.sleep(retry_after)
                    continue
                else:
                    raise

            yield r.json()

            next_url = get_next_url_from_headers(r.headers)
            if next_url:
                url = next_url
                is_absolute = True
            else:
                break
