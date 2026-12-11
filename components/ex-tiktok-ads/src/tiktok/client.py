import json
from typing import List, Generator, Dict

from keboola.http_client import HttpClient

SANDBOX_URL = "https://sandbox-ads.tiktok.com/open_api/"
PRODUCTION_URL = "https://business-api.tiktok.com/open_api/"
DEFAULT_API_VERSION = "v1.3/"
INTEGRATED_REPORTS_ENDPOINT = "report/integrated/get"
GMV_MAX_REPORT_ENDPOINT = "gmv_max/report/get/"
GMV_MAX_STORE_LIST_ENDPOINT = "gmv_max/store/list/"
GMV_MAX_DEFAULT_PAGE_SIZE = 1000

OK_MESSAGE = "OK"
PERMISSION_ERROR_CODES = {40001, 40002, 40100, 40105, 40110}
PERMISSION_ERROR_KEYWORDS = ("permission", "scope", "unauthorized", "not authorized", "access denied")


class TikTokClientException(Exception):
    pass


class TikTokClient(HttpClient):
    def __init__(self, access_token, sandbox=False):
        base_url = "".join([PRODUCTION_URL, DEFAULT_API_VERSION])
        if sandbox:
            base_url = "".join([SANDBOX_URL, DEFAULT_API_VERSION])

        auth_header = {"Access-Token": access_token, 'Content-Type': 'application/json'}

        super().__init__(base_url, auth_header=auth_header)

    def get_integrated_report(self, advertiser_id: str, report_type: str, dimensions: List[str], date_from: str,
                              date_to: str, filters: List[Dict] = None, service_type: str = None,
                              data_level: str = None, metrics: List[str] = None) -> Generator:
        params = {"advertiser_id": advertiser_id,
                  "report_type": report_type,
                  "start_date": date_from,
                  "end_date": date_to,
                  "dimensions": self._get_string_of_list(dimensions)}

        if data_level and data_level != "NOT_DEFINED":
            params["data_level"] = data_level
        if metrics:
            params["metrics"] = self._get_string_of_list(metrics)
        if filters:
            params["filtering"] = filters
        if service_type:
            params["service_type"] = service_type
        return self._paginate(params)

    def _paginate(self, params: Dict) -> Generator:
        report_data: Dict = self.get(endpoint_path=INTEGRATED_REPORTS_ENDPOINT, params=params)  # noqa
        if report_data.get("message") != OK_MESSAGE:
            raise TikTokClientException(report_data.get("message"))
        page_info = report_data.get("data").get("page_info")
        total_pages = page_info.get("total_page")
        yield report_data.get("data").get("list")
        for page_num in range(2, total_pages + 1):
            params["page"] = page_num
            report_data: Dict = self.get(endpoint_path=INTEGRATED_REPORTS_ENDPOINT, params=params)  # noqa
            if report_data.get("message") != OK_MESSAGE:
                raise TikTokClientException(report_data.get("message"))
            yield report_data.get("data").get("list")

    @staticmethod
    def _get_string_of_list(list_to_convert: List[str]) -> str:
        quoted_word_list = ",".join(f"\"{word}\"" for word in list_to_convert)
        return f"[{quoted_word_list}]"

    def get_authorized_ad_accounts(self, app_id: str, app_secret: str) -> List[Dict]:
        params = {"app_id": app_id,
                  "secret": app_secret}
        return self.get(endpoint_path="oauth2/advertiser/get", params=params).get("data", {}).get('list', [])

    def get_gmv_max_stores(self, advertiser_id: str) -> List[Dict]:
        params = {"advertiser_id": advertiser_id}
        response: Dict = self.get(endpoint_path=GMV_MAX_STORE_LIST_ENDPOINT, params=params)
        self._check_gmv_max_response(response)
        return (response.get("data") or {}).get("store_list") or []

    def get_gmv_max_report(self, advertiser_id: str, store_id: str, dimensions: List[str], metrics: List[str],
                           date_from: str, date_to: str,
                           page_size: int = GMV_MAX_DEFAULT_PAGE_SIZE) -> Generator:
        params = {
            "advertiser_id": advertiser_id,
            "store_ids": json.dumps([store_id]),
            "dimensions": json.dumps(dimensions),
            "metrics": json.dumps(metrics),
            "start_date": date_from,
            "end_date": date_to,
            "page_size": page_size,
        }
        return self._paginate_gmv_max(params)

    def _paginate_gmv_max(self, params: Dict) -> Generator:
        request_params = dict(params)
        report_data: Dict = self.get(endpoint_path=GMV_MAX_REPORT_ENDPOINT, params=request_params)
        self._check_gmv_max_response(report_data)
        data = report_data.get("data") or {}
        page_info = data.get("page_info") or {}
        total_pages = page_info.get("total_page") or 0
        yield data.get("list") or []
        for page_num in range(2, total_pages + 1):
            request_params["page"] = page_num
            report_data = self.get(endpoint_path=GMV_MAX_REPORT_ENDPOINT, params=request_params)
            self._check_gmv_max_response(report_data)
            data = report_data.get("data") or {}
            yield data.get("list") or []

    @staticmethod
    def _check_gmv_max_response(response: Dict) -> None:
        message = response.get("message")
        code = response.get("code")
        if message == OK_MESSAGE:
            return
        detail = f"TikTok API error (code {code}): {message}" if code is not None else str(message)
        is_permission_error = (
            code in PERMISSION_ERROR_CODES
            or any(keyword in str(message or "").lower() for keyword in PERMISSION_ERROR_KEYWORDS)
        )
        if is_permission_error:
            detail = (
                f"{detail}. Please verify that the TikTok OAuth app has GMV Max permissions enabled "
                "and re-authorize the configuration if needed."
            )
        raise TikTokClientException(detail)
