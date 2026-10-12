import logging
import time
from dataclasses import dataclass
from typing import Dict, FrozenSet, Generator, Iterator, Literal, Mapping, Optional, List

from keboola.component.exceptions import UserException
from keboola.http_client import HttpClient
from requests import Response, JSONDecodeError
from requests.exceptions import HTTPError

from dateutils import DatetimePeriod, UnixTimestampPeriod

ALLOWED_RESPONSE_FORMATS = Literal['json', 'csv']
BASE_URL = "https://api.zbozi.cz/"
MAX_UNPROCESSED_ITEM_STATISITCS_REPORT_REQUESTS = 5
MAX_ITEM_STATISITCS_REPORT_REQUESTS_PER_DAY = 50
MAX_ITEM_STATISITCS_REPORT_QUEUE_INFO_AGE_SECONDS = 6

AGGREGATED_STATISTICS_GRANULARITY_TYPE = Literal['hourly', 'daily', 'monthly']

REPORT_POLLING_INTERVAL = 30
REQUEST_RETRIES_TIMEOUT_SECONDS = 60 * 30    # 30 minutes
CHUNK_SIZE = 1024 * 8    # 8 MiB

DAY_SECONDS = 24 * 60 * 60    # 24 hours

AGGREGATED_STATISTICS_RATE_LIMIT_REFRESH_PERIOD_SECONDS = 20
STATISTICS_BY_CATEGORY_RATE_LIMIT_REFRESH_PERIOD_SECONDS = 8


@dataclass(slots=True, frozen=True)
class RateLimitInfo:
    retry_after: int
    requests_limit: int
    remaining_requests: int
    reset_time: int

    @classmethod
    def from_headers_dict(cls, headers_dict: Mapping):
        return cls(retry_after=int(headers_dict['Retry-After']),
                   requests_limit=int(headers_dict['X-RateLimit-Limit']),
                   remaining_requests=int(headers_dict['X-RateLimit-Remaining']),
                   reset_time=int(headers_dict['X-RateLimit-Reset']))


@dataclass(slots=True)
class ItemStatisticsReport:
    timestamp_from: int
    timestamp_to: int
    requested_at: Optional[int] = None
    processed: bool = False
    request_id: Optional[int] = None
    data_format: ALLOWED_RESPONSE_FORMATS = 'csv'
    data: Optional[Iterator[bytes]] = None

    @classmethod
    def from_request_dict(cls, request_dict: Dict):
        return cls(timestamp_from=request_dict['dateFrom'],
                   timestamp_to=request_dict['dateTo'],
                   requested_at=request_dict['created'],
                   processed=request_dict['processed'],
                   request_id=request_dict['requestId'],
                   data_format=request_dict['dataFormat'])

    def __str__(self) -> str:
        datetime_period = DatetimePeriod.from_unix_timestamp_period(
            UnixTimestampPeriod(timestamp_from=self.timestamp_from, timestamp_to=self.timestamp_to))
        return (f'Item statistics report for the {str(datetime_period)} with request ID of {self.request_id}'
                if self.request_id else f'Item statistics report for the {str(datetime_period)}')


@dataclass(slots=True, frozen=True)
class ItemStatisticsReportQueueInfo:
    obtained_at_timestamp: int
    requests_list: List[ItemStatisticsReport]

    @property
    def age_seconds(self):
        return time.time() - self.obtained_at_timestamp

    @property
    def is_stale(self):
        return self.age_seconds > MAX_ITEM_STATISITCS_REPORT_QUEUE_INFO_AGE_SECONDS

    @property
    def unprocessed_requests(self):
        return [report_request_info for report_request_info in self.requests_list if not report_request_info.processed]

    @property
    def unprocessed_requests_amount(self):
        return len(self.unprocessed_requests)

    @property
    def requests_in_the_last_24hrs(self):
        exactly_24_hrs_ago_timestamp = time.time() - DAY_SECONDS
        return [
            report_request_info for report_request_info in self.requests_list
            if report_request_info.requested_at > exactly_24_hrs_ago_timestamp
        ]

    @property
    def requests_in_the_last_24hrs_amount(self):
        return len(self.requests_in_the_last_24hrs)

    @property
    def unprocessed_requests_limit_slack(self):
        return MAX_UNPROCESSED_ITEM_STATISITCS_REPORT_REQUESTS - self.unprocessed_requests_amount

    @property
    def last_24hrs_limit_slack(self):
        return MAX_ITEM_STATISITCS_REPORT_REQUESTS_PER_DAY - self.requests_in_the_last_24hrs_amount

    @property
    def space_left(self):
        return min(self.unprocessed_requests_limit_slack, self.last_24hrs_limit_slack)

    @property
    def processed_requests(self):
        return [report_request_info for report_request_info in self.requests_list if report_request_info.processed]

    @property
    def processed_request_ids(self) -> FrozenSet[int]:
        return frozenset(report_request_info.request_id for report_request_info in self.processed_requests)

    def seconds_until_slack_in_24hrs_limit(self, n: int = 1) -> float:
        if n < 0:
            raise ValueError("Input argument must be positive.")
        if self.last_24hrs_limit_slack >= n:
            return 0.0
        requests_created_at_ordered: List[int] = sorted(
            report_request_info.requested_at for report_request_info in self.requests_in_the_last_24hrs)
        exactly_24_hrs_ago_timestamp = time.time() - DAY_SECONDS
        return requests_created_at_ordered[n - 1] - exactly_24_hrs_ago_timestamp


class ZboziCZAPIClientException(Exception):
    pass


class ZboziCZAPIClient(HttpClient):
    def __init__(self, shop_id: int, api_key: str):
        self.shop_id = shop_id
        super().__init__(base_url=BASE_URL, auth=(self.shop_id, api_key))
        self.rate_limit_infos: Dict[str, RateLimitInfo] = {}
        self._item_statistics_report_queue_info: Optional[ItemStatisticsReportQueueInfo] = None

    @property
    def item_statistics_report_queue_info(self):
        self.update_item_statistics_report_queue_info()
        return self._item_statistics_report_queue_info

    def request_endpoint(self,
                         endpoint_path: str,
                         http_method: str,
                         api_method_name: str,
                         expected_response_format: ALLOWED_RESPONSE_FORMATS = 'json',
                         **kwargs) -> Dict | Response:

        start_time = time.time()
        while time.time() - start_time < REQUEST_RETRIES_TIMEOUT_SECONDS:    # Loop until return or timeout for retries
            self._wait_until_rate_limit_reset(api_method_name)

            try:
                response = self._request_raw(http_method, endpoint_path, **kwargs)
            except HTTPError as http_err:
                raise ZboziCZAPIClientException(http_err) from http_err

            if response.status_code in (200, 201, 302, 429, 500, 504):
                self._update_rate_limit_info(api_method_name, response)

            if response.status_code in (200, 201):    # Response status OK
                if expected_response_format == 'json':
                    try:
                        return response.json()
                    except JSONDecodeError as json_error:
                        raise ZboziCZAPIClientException(json_error) from json_error
                elif expected_response_format == 'csv':
                    return response
                else:
                    raise ZboziCZAPIClientException(f'Unexpected response format specified: {expected_response_format}')
            elif response.status_code == 302:    # Response not ready yet, retrying
                pass
            elif response.status_code == 401:    # Unauthorized
                raise ZboziCZAPIClientException(
                    'Invalid API authorization, please check the Shop ID and API key provided are valid.')
            elif response.status_code == 403:    # User does not have access to given resource.
                raise ZboziCZAPIClientException('User does not have access to given resource,'
                                                ' please check you have permission to access the API resource.')
            elif response.status_code == 404:    # Resource not found
                raise ZboziCZAPIClientException('Requested resource not found.')
            elif response.status_code == 429:    # Ran out of request rate limit, retrying
                pass
            else:
                raise ZboziCZAPIClientException(f'Unexpected API response status code: {response.status_code}')
        raise ZboziCZAPIClientException(f"Request retries timed out after {round(time.time() - start_time)} seconds.")

    def get_shop(self) -> Dict:    # Only implemented for testing purposes
        http_method = 'GET'
        api_method_name = http_method + '_shop'
        endpoint_path = 'v1/shops/' + str(self.shop_id)
        return self.request_endpoint(endpoint_path=endpoint_path,
                                     http_method=http_method,
                                     api_method_name=api_method_name)

    def get_shop_aggregated_statistics_report(self, timestamp_from: int, timestamp_to: int,
                                              granularity: AGGREGATED_STATISTICS_GRANULARITY_TYPE) -> Dict:
        http_method = 'GET'
        api_method_name = http_method + '_shop_aggregated_statistics'
        endpoint_path = 'v1/shop/statistics/aggregated'
        params = {"timestampFrom": timestamp_from, "timestampTo": timestamp_to, "granularity": granularity}
        return self.request_endpoint(endpoint_path=endpoint_path,
                                     http_method=http_method,
                                     api_method_name=api_method_name,
                                     params=params)

    def get_shop_item_statistics_report_queue(self) -> Dict:
        http_method = 'GET'
        api_method_name = http_method + '_shop_item_statistics_report_queue'
        endpoint_path = 'v1/shop/statistics/item'
        return self.request_endpoint(endpoint_path=endpoint_path,
                                     http_method=http_method,
                                     api_method_name=api_method_name)

    def post_shop_item_statistics_report_request(self,
                                                 timestamp_from: int,
                                                 timestamp_to: int,
                                                 data_format: ALLOWED_RESPONSE_FORMATS = 'csv') -> Dict:
        http_method = 'POST'
        api_method_name = http_method + '_shop_item_statistics_report_request'
        endpoint_path = 'v1/shop/statistics/item'
        params = {"timestampFrom": timestamp_from, "timestampTo": timestamp_to, "dataFormat": data_format}
        start_time = time.time()
        while time.time() - start_time < REQUEST_RETRIES_TIMEOUT_SECONDS:
            if self.item_statistics_report_queue_info.space_left > 0:
                return self.request_endpoint(endpoint_path=endpoint_path,
                                             http_method=http_method,
                                             api_method_name=api_method_name,
                                             params=params)
            else:
                seconds_until_slack_in_24hrs_limit = \
                    self.item_statistics_report_queue_info.seconds_until_slack_in_24hrs_limit()
                if seconds_until_slack_in_24hrs_limit > REQUEST_RETRIES_TIMEOUT_SECONDS:
                    raise UserException(f"Rate limit hit, the shop item statistics report can't be enqueued"
                                        f" sooner than in {(seconds_until_slack_in_24hrs_limit / 60):.2f} minutes."
                                        f"Please run this extractor later.")
                logging.debug(f'Item statitics report queue is full'
                              f' (it contains'
                              f' {self.item_statistics_report_queue_info.unprocessed_requests_amount} requests),'
                              f' waiting {REPORT_POLLING_INTERVAL} until there are'
                              f' less than {MAX_UNPROCESSED_ITEM_STATISITCS_REPORT_REQUESTS} unprocessed requests.')
                time.sleep(REPORT_POLLING_INTERVAL)
        raise ZboziCZAPIClientException(f"Request retries timed out after {round(time.time() - start_time)} seconds.")

    def get_shop_item_statistics_report_in_csv(self, request_id: int) -> Iterator[bytes]:
        http_method = 'GET'
        api_method_name = http_method + '_shop_item_statistics_report_in_csv'
        endpoint_path = 'v1/shop/statistics/item/csv'
        params = {'requestId': request_id}
        response: Response = self.request_endpoint(endpoint_path=endpoint_path,
                                                   http_method=http_method,
                                                   api_method_name=api_method_name,
                                                   expected_response_format='csv',
                                                   params=params,
                                                   stream=True)
        return response.iter_content(chunk_size=CHUNK_SIZE)

    def get_shop_statistics_by_category_report(self, timestamp_from: int, timestamp_to: int) -> Dict:
        http_method = 'GET'
        api_method_name = http_method + '_shop_statistics_by_category_report'
        endpoint_path = 'v1/shop/statistics/category'
        params = {"timestampFrom": timestamp_from, "timestampTo": timestamp_to}
        return self.request_endpoint(endpoint_path=endpoint_path,
                                     http_method=http_method,
                                     api_method_name=api_method_name,
                                     params=params)

    def download_shop_item_statistics_reports_batch(self,
                                                    report_request_specs:
                                                    List[ItemStatisticsReport]) \
            -> Generator[ItemStatisticsReport, None, None]:
        if len(report_request_specs) > MAX_ITEM_STATISITCS_REPORT_REQUESTS_PER_DAY:
            raise UserException(f"Can't request no more than"
                                f" {MAX_ITEM_STATISITCS_REPORT_REQUESTS_PER_DAY} item statistics reports at once.")
        time_until_enough_slack_for_batch = \
            self.item_statistics_report_queue_info.seconds_until_slack_in_24hrs_limit(
                len(report_request_specs))
        if time_until_enough_slack_for_batch > REQUEST_RETRIES_TIMEOUT_SECONDS:
            raise UserException(f"Rate limit hit, the shop item statistics report batch can't be enqueued"
                                f" sooner than in {(time_until_enough_slack_for_batch / 60):.2f} minutes."
                                f"Please run this extractor later.")
        reports_to_enqueue = report_request_specs.copy()
        reports_to_download: List[ItemStatisticsReport] = []

        while len(reports_to_enqueue) > 0 or len(reports_to_download) > 0:
            for _ in range(min(self.item_statistics_report_queue_info.space_left, len(reports_to_enqueue))):
                report = reports_to_enqueue.pop(0)
                timestamp_from: int = report.timestamp_from
                timestamp_to: int = report.timestamp_to
                report_request_response_dict = \
                    self.post_shop_item_statistics_report_request(timestamp_from=timestamp_from,
                                                                  timestamp_to=timestamp_to)
                request_id: int = report_request_response_dict['data']['requestId']
                report.request_id = request_id
                reports_to_download.append(report)

                logging.debug(f'{str(report)} was enqueued successfully.')
            for _ in range(len(reports_to_download)):
                report = reports_to_download.pop(0)
                if report.request_id in self.item_statistics_report_queue_info.processed_request_ids:
                    report.data = self.get_shop_item_statistics_report_in_csv(report.request_id)
                    yield report
                else:
                    reports_to_download.append(report)
            if reports_to_enqueue:
                reports_to_enqueue_str = ',\n'.join(str(report_to_enqueue) for report_to_enqueue in reports_to_enqueue)
                logging.info(f'Some item statistics reports could not be enqueued,'
                             f' retrying.'
                             f' Reports left to enqueue:\n{reports_to_enqueue_str}.')
            if reports_to_download:
                reports_to_download_str = ',\n'.join(
                    str(report_to_download) for report_to_download in reports_to_download)
                logging.info(f'Some enqueued item statistics reports are not ready yet,'
                             f' retrying.'
                             f' Reports left to download:\n{reports_to_download_str}.')
            if len(reports_to_enqueue) > 0 or len(reports_to_download) > 0:
                logging.info(f'Waiting for reports to get processed on the server,'
                             f' going to poll the API again in {REPORT_POLLING_INTERVAL} seconds.')
                time.sleep(REPORT_POLLING_INTERVAL)

    def _update_rate_limit_info(self, api_method_name: str, response: Response):
        try:
            self.rate_limit_infos[api_method_name] = RateLimitInfo.from_headers_dict(response.headers)
        except KeyError as key_err:
            raise ZboziCZAPIClientException(key_err) from key_err
        except ValueError as val_err:
            raise ZboziCZAPIClientException(val_err) from val_err

    def _wait_until_rate_limit_reset(self, api_method_name: str):
        rate_limit_info = self.rate_limit_infos.get(api_method_name)
        if rate_limit_info and rate_limit_info.remaining_requests < 1:
            seconds_until_rate_limit_reset = rate_limit_info.reset_time - time.time()
            if seconds_until_rate_limit_reset > 0:
                logging.info(f'API request rate limit exceeded,'
                             f' waiting {seconds_until_rate_limit_reset:.3f} seconds until quota restarts.')
                time.sleep(seconds_until_rate_limit_reset)

    def update_item_statistics_report_queue_info(self, force: bool = False):
        if not force and self._item_statistics_report_queue_info:
            if not self._item_statistics_report_queue_info.is_stale:
                return    # Do not update if info is not stale.
        item_statistics_report_queue_dict = self.get_shop_item_statistics_report_queue()
        obtained_at_timestamp = time.time()
        self._item_statistics_report_queue_info = \
            ItemStatisticsReportQueueInfo(obtained_at_timestamp=obtained_at_timestamp,
                                          requests_list=[ItemStatisticsReport.from_request_dict(d)
                                                         for d in item_statistics_report_queue_dict['data']])
