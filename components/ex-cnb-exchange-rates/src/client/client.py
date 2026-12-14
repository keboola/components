import logging

from datetime import date
from typing import Dict, List, Optional

from backoff import on_exception, expo
from requests import RequestException

from keboola.http_client import HttpClient

BASE_URL = 'https://api.cnb.cz/cnbapi/exrates/'
DAILY_RATES_ENDPOINT = 'daily'
REQUEST_TIMEOUT_SECONDS = 15
MAX_TRIES = 5


class CNBRatesClientException(Exception):
    pass


class CNBRatesClient(HttpClient):

    def __init__(self):
        # get_daily_rates retries; the retries built into HttpClient would multiply with it.
        super().__init__(base_url=BASE_URL, max_retries=0, status_forcelist=())

    @staticmethod
    def _parse_rates(rates: List[Dict], dt: date, today: date, curr_flag: bool,
                     currencies: Optional[List[str]]) -> List[List[str]]:
        use_valid_for = dt == today and not curr_flag
        return [
            [
                rate['validFor'] if use_valid_for else dt.strftime('%Y-%m-%d'),
                rate['country'],
                rate['currency'],
                str(rate['amount']),
                rate['currencyCode'],
                rate['rate'],
            ]
            for rate in rates
            if currencies is None or rate['currencyCode'] in currencies
        ]

    @on_exception(expo, CNBRatesClientException, max_tries=MAX_TRIES)
    def get_daily_rates(self, dt: date) -> List[Dict]:
        try:
            response = self.get_raw(
                DAILY_RATES_ENDPOINT,
                params={'date': dt.strftime('%Y-%m-%d'), 'lang': 'CZ'},
                timeout=REQUEST_TIMEOUT_SECONDS
            )
        except RequestException as exc:
            raise CNBRatesClientException(str(exc)) from exc

        if not response.ok:
            raise CNBRatesClientException(f"HTTP status {response.status_code} for date {dt}")

        try:
            # parse_float=str keeps the trailing zeros of the rate ("3.390").
            return response.json(parse_float=str)['rates']
        except (ValueError, KeyError, TypeError) as exc:
            raise CNBRatesClientException(f"unexpected response for date {dt}") from exc

    def get_rates(self, dates: List[date], today: date, curr_flag: bool,
                  currencies: Optional[List[str]]) -> List[List[str]]:
        data = []
        logging.info(f"Fetching CNB rates for {len(dates)} days")
        for d in dates:
            data.extend(self._parse_rates(self.get_daily_rates(d), d, today, curr_flag, currencies))

        return data
