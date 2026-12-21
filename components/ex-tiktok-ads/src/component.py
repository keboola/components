import csv
import datetime
import logging
import os
import re
import string
import warnings
from typing import Tuple, List, Dict

import dateparser
from keboola.component.base import ComponentBase, sync_action
from keboola.component.dao import TableDefinition
from keboola.component.exceptions import UserException
from keboola.component.sync_actions import SelectElement
from keboola.utils.helpers import comma_separated_values_to_list

from tiktok import TikTokClient, TikTokClientException

KEY_ACCESS_TOKEN = "#access_token"

KEY_ADVERTISER_ID = "advertiser_id"

KEY_REPORT_SETTINGS = "report_settings"
KEY_REPORT_SETTINGS_DATE_FROM = "date_from"
KEY_REPORT_SETTINGS_DATE_TO = "date_to"
KEY_REPORT_SETTINGS_METRICS = "metrics"
KEY_REPORT_SETTINGS_DIMENSIONS = "dimensions"
KEY_REPORT_SETTINGS_REPORT_TYPE = "report_type"
KEY_REPORT_SETTINGS_SERVICE_TYPE = "service_type"
KEY_REPORT_SETTINGS_DATA_LEVEL = "data_level"
KEY_REPORT_SETTINGS_STORE_IDS = "store_ids"

KEY_REPORT_SETTINGS_FILTER = "filters"

REPORT_TYPE_GMV_MAX = "GMV_MAX"
GMV_MAX_MAX_DIMENSIONS = 3
GMV_MAX_MAX_METRICS = 100
GMV_MAX_CHUNK_DAYS_HOURLY = 1
GMV_MAX_CHUNK_DAYS_DAILY = 30
GMV_MAX_CHUNK_DAYS_DEFAULT = 365

KEY_DESTINATION = "destination"
KEY_DESTINATION_INCREMENTAL = "incremental"
KEY_DESTINATION_OUTPUT_TABLE_NAME = "output_table_name"

REQUIRED_PARAMETERS = [KEY_REPORT_SETTINGS, KEY_DESTINATION]
REQUIRED_REPORT_SETTINGS_BASE_PARAMETERS = [KEY_REPORT_SETTINGS_DATE_FROM, KEY_REPORT_SETTINGS_DATE_TO,
                                            KEY_REPORT_SETTINGS_DIMENSIONS, KEY_REPORT_SETTINGS_REPORT_TYPE,
                                            KEY_REPORT_SETTINGS_METRICS]
REQUIRED_REPORT_SETTINGS_PARAMETERS = REQUIRED_REPORT_SETTINGS_BASE_PARAMETERS + [KEY_REPORT_SETTINGS_SERVICE_TYPE]
REQUIRED_DESTINATION_PARAMETERS = [KEY_DESTINATION_INCREMENTAL, KEY_DESTINATION_OUTPUT_TABLE_NAME]
REQUIRED_IMAGE_PARS = []

KEY_DATE_FORMAT = "%Y-%m-%d"

warnings.filterwarnings(
    "ignore",
    message="The localize method is no longer necessary, as this time zone supports the fold attribute",
)


class Component(ComponentBase):

    def __init__(self):
        super().__init__()
        self._tiktok_client: TikTokClient

    def _init_tiktok_client(self) -> None:
        access_token = self.configuration.parameters.get(KEY_ACCESS_TOKEN)
        if not access_token:
            access_token = self._get_access_token()
        self._tiktok_client = TikTokClient(access_token, sandbox=False)

    def run(self):
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)

        report_settings = self.configuration.parameters.get(KEY_REPORT_SETTINGS)
        is_gmv_max = self._is_gmv_max_report(report_settings)
        required_report_params = (
            REQUIRED_REPORT_SETTINGS_BASE_PARAMETERS if is_gmv_max else REQUIRED_REPORT_SETTINGS_PARAMETERS
        )
        self._validate_parameters(report_settings, required_report_params, 'config parameters')
        self._validate_parameters(self.configuration.parameters.get(KEY_DESTINATION),
                                  REQUIRED_DESTINATION_PARAMETERS, 'config parameters')

        if is_gmv_max:
            dimensions = comma_separated_values_to_list(report_settings.get(KEY_REPORT_SETTINGS_DIMENSIONS))
            metrics = comma_separated_values_to_list(report_settings.get(KEY_REPORT_SETTINGS_METRICS))
            self._validate_gmv_max_settings(dimensions, metrics)

        self._add_last_run_to_state()

        params = self.configuration.parameters
        self._init_tiktok_client()

        destination = params.get(KEY_DESTINATION)
        destination_incremental = destination.get(KEY_DESTINATION_INCREMENTAL)
        outfile_name = self._normalize_table_name(destination.get(KEY_DESTINATION_OUTPUT_TABLE_NAME))

        columns, primary_keys = self._get_columns_and_keys()

        if destination_incremental and not ("stat_time_day" in columns or "stat_time_hour" in columns):
            logging.warning("You are using incremental mode, but are not using any dimension for time/date, "
                            "therefore you are overwriting data in the source."
                            " And you will not know the range of the data. We encourage you to use stat_time_day "
                            "in the dimensions if possible")

        table = self.create_out_table_definition(outfile_name,
                                                 columns=columns,
                                                 primary_key=primary_keys,
                                                 incremental=destination_incremental,
                                                 is_sliced=True)
        self.create_sliced_file(table.full_path)

        self._fetch_and_save_all_report_data(self._tiktok_client, table)
        self.write_manifest(table)

    def _fetch_and_save_all_report_data(self, tiktok_client: TikTokClient, table: TableDefinition) -> None:
        params = self.configuration.parameters
        advertiser_ids = self._get_advertiser_ids()
        report_settings = params.get(KEY_REPORT_SETTINGS)
        filters = report_settings.get(KEY_REPORT_SETTINGS_FILTER)
        report_type = report_settings.get(KEY_REPORT_SETTINGS_REPORT_TYPE)
        service_type = report_settings.get(KEY_REPORT_SETTINGS_SERVICE_TYPE)
        data_level = report_settings.get(KEY_REPORT_SETTINGS_DATA_LEVEL)

        date_from, date_to = self._get_report_date_range()

        metrics = comma_separated_values_to_list(report_settings.get(KEY_REPORT_SETTINGS_METRICS))
        dimensions = comma_separated_values_to_list(report_settings.get(KEY_REPORT_SETTINGS_DIMENSIONS))

        logging.info(f"Fetching Data for Advertisers : {advertiser_ids}")

        if self._is_gmv_max_report(report_settings):
            configured_store_ids = self._get_configured_store_ids()
            chunk_days = self._get_gmv_max_chunk_days(dimensions)
            date_chunks = self._split_date_range(date_from, date_to, chunk_days)
            has_time_dimension = "stat_time_day" in dimensions or "stat_time_hour" in dimensions
            if not has_time_dimension and len(date_chunks) > 1:
                raise UserException(
                    f"GMV Max date range ({date_from} to {date_to}) exceeds {GMV_MAX_CHUNK_DAYS_DEFAULT} days "
                    "without a time dimension (stat_time_day or stat_time_hour). Add a time dimension or narrow "
                    f"the date range to {GMV_MAX_CHUNK_DAYS_DEFAULT} days or fewer to avoid overwriting "
                    "per-chunk totals."
                )
            multiple_advertisers = len(advertiser_ids) > 1
            matched_store_ids = set()
            for advertiser_id in advertiser_ids:
                adv_id_str = str(advertiser_id)
                logging.info(f"Fetching GMV Max Data for Advertiser : {adv_id_str}")
                store_ids = self._get_store_ids_for_advertiser(
                    tiktok_client, adv_id_str, configured_store_ids, filter_by_advertiser=multiple_advertisers
                )
                if not store_ids:
                    logging.warning(f"No GMV Max available stores found for advertiser {adv_id_str}, skipping.")
                    continue
                matched_store_ids.update(store_ids)
                for store_id in store_ids:
                    self._fetch_and_save_gmv_max_report_data(
                        tiktok_client, table, adv_id_str, store_id, dimensions, metrics, date_chunks
                    )
            if configured_store_ids and multiple_advertisers:
                unmatched = [s for s in configured_store_ids if s not in matched_store_ids]
                if unmatched:
                    logging.warning(
                        f"Configured GMV Max store_ids not available for any selected advertiser: {unmatched}"
                    )
            return

        for advertiser_id in advertiser_ids:
            logging.info(f"Fetching Data for Advertiser : {advertiser_id}")
            self._fetch_and_save_report_data(tiktok_client, table, str(advertiser_id), report_type, dimensions,
                                             date_from, date_to, filters, service_type, data_level, metrics)

    @staticmethod
    def _sanitize_filename_part(value: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]", "_", value)

    @staticmethod
    def _fetch_and_save_gmv_max_report_data(tiktok_client: TikTokClient, table: TableDefinition,
                                            advertiser_id: str, store_id: str, dimensions: List[str],
                                            metrics: List[str],
                                            date_chunks: List[Tuple[str, str]]) -> None:
        safe_adv = Component._sanitize_filename_part(advertiser_id)
        safe_store = Component._sanitize_filename_part(store_id)
        slice_path = os.path.join(table.full_path, f"{safe_adv}_{safe_store}.csv")
        with open(slice_path, 'w') as f:
            dict_writer = csv.DictWriter(f, fieldnames=table.columns, extrasaction="ignore")
            try:
                for chunk_start, chunk_end in date_chunks:
                    logging.info(
                        f"Fetching GMV Max report for advertiser {advertiser_id}, "
                        f"store {store_id}, {chunk_start} to {chunk_end}"
                    )
                    for i, page in enumerate(tiktok_client.get_gmv_max_report(
                        advertiser_id,
                        store_id,
                        dimensions,
                        metrics,
                        chunk_start,
                        chunk_end,
                    )):
                        if i % 100 == 0:
                            logging.info(
                                f"Fetching page {i} for advertiser {advertiser_id}, store {store_id}"
                            )
                        for datum in page:
                            dict_writer.writerow({
                                **(datum.get("dimensions") or {}),
                                **(datum.get("metrics") or {}),
                                "ex_advertiser_id": advertiser_id,
                                "ex_store_id": store_id,
                            })
            except TikTokClientException as tiktok_exc:
                raise UserException(tiktok_exc) from tiktok_exc

    @staticmethod
    def _fetch_and_save_report_data(tiktok_client: TikTokClient, table: TableDefinition, advertiser_id: str,
                                    report_type: str, dimensions: List[str], date_from: str,
                                    date_to: str, filters: List[Dict], service_type: str, data_level: str,
                                    metrics: List[str]) -> None:

        with open(f"{table.full_path}/{advertiser_id}.csv", 'w') as f:
            dict_writer = csv.DictWriter(f, fieldnames=table.columns)
            try:
                for i, page in enumerate(tiktok_client.get_integrated_report(advertiser_id,
                                                                             report_type,
                                                                             dimensions,
                                                                             date_from,
                                                                             date_to,
                                                                             filters=filters,
                                                                             service_type=service_type,
                                                                             data_level=data_level,
                                                                             metrics=metrics)):
                    if i % 100 == 0:
                        logging.info(f"Fetching page {i} for advertiser {advertiser_id}")
                    for datum in page:
                        dict_writer.writerow({**datum["dimensions"],
                                              **datum["metrics"],
                                              **{"ex_advertiser_id": advertiser_id}})
            except TikTokClientException as tiktok_exc:
                raise UserException(tiktok_exc) from tiktok_exc

    def _get_columns_and_keys(self) -> Tuple[List[str], List[str]]:
        params = self.configuration.parameters
        report_settings = params.get(KEY_REPORT_SETTINGS)
        metrics = comma_separated_values_to_list(report_settings.get(KEY_REPORT_SETTINGS_METRICS))
        dimensions = comma_separated_values_to_list(report_settings.get(KEY_REPORT_SETTINGS_DIMENSIONS))
        if self._is_gmv_max_report(report_settings):
            columns = ["ex_advertiser_id", "ex_store_id"] + dimensions + metrics
            primary_key = ["ex_advertiser_id", "ex_store_id"] + dimensions
            return columns, primary_key
        columns = ["ex_advertiser_id"] + dimensions + metrics
        primary_key = ["ex_advertiser_id"] + dimensions
        return columns, primary_key

    @staticmethod
    def _is_gmv_max_report(report_settings: Dict) -> bool:
        return bool(report_settings) and report_settings.get(KEY_REPORT_SETTINGS_REPORT_TYPE) == REPORT_TYPE_GMV_MAX

    @staticmethod
    def _validate_gmv_max_settings(dimensions: List[str], metrics: List[str]) -> None:
        if not dimensions:
            raise UserException("GMV Max reports require at least 1 dimension.")
        if len(dimensions) > GMV_MAX_MAX_DIMENSIONS:
            raise UserException(
                f"GMV Max reports support at most {GMV_MAX_MAX_DIMENSIONS} dimensions, "
                f"got {len(dimensions)}: {', '.join(dimensions)}."
            )
        if not metrics:
            raise UserException("GMV Max reports require at least 1 metric.")
        if len(metrics) > GMV_MAX_MAX_METRICS:
            raise UserException(
                f"GMV Max reports support at most {GMV_MAX_MAX_METRICS} metrics, got {len(metrics)}."
            )

    @staticmethod
    def _get_gmv_max_chunk_days(dimensions: List[str]) -> int:
        if "stat_time_hour" in dimensions:
            return GMV_MAX_CHUNK_DAYS_HOURLY
        if "stat_time_day" in dimensions:
            return GMV_MAX_CHUNK_DAYS_DAILY
        return GMV_MAX_CHUNK_DAYS_DEFAULT

    @staticmethod
    def _split_date_range(date_from: str, date_to: str, chunk_days: int) -> List[Tuple[str, str]]:
        start = datetime.datetime.strptime(date_from, KEY_DATE_FORMAT).date()
        end = datetime.datetime.strptime(date_to, KEY_DATE_FORMAT).date()
        if start > end:
            raise UserException(f"Start date ({date_from}) cannot be after end date ({date_to}).")
        chunks: List[Tuple[str, str]] = []
        current = start
        while current <= end:
            chunk_end = min(current + datetime.timedelta(days=chunk_days - 1), end)
            chunks.append((current.strftime(KEY_DATE_FORMAT), chunk_end.strftime(KEY_DATE_FORMAT)))
            current = chunk_end + datetime.timedelta(days=1)
        return chunks

    def _get_configured_store_ids(self) -> List[str]:
        report_settings = self.configuration.parameters.get(KEY_REPORT_SETTINGS) or {}
        raw_store_ids = report_settings.get(KEY_REPORT_SETTINGS_STORE_IDS)
        if not raw_store_ids:
            return []
        if isinstance(raw_store_ids, str):
            return [s for s in comma_separated_values_to_list(raw_store_ids) if s]
        return [str(s).strip() for s in raw_store_ids if str(s).strip()]

    @staticmethod
    def _get_store_ids_for_advertiser(tiktok_client: TikTokClient, advertiser_id: str,
                                      configured_store_ids: List[str],
                                      filter_by_advertiser: bool = False) -> List[str]:
        if configured_store_ids and not filter_by_advertiser:
            return configured_store_ids
        try:
            stores = tiktok_client.get_gmv_max_stores(advertiser_id)
        except TikTokClientException as tiktok_exc:
            raise UserException(tiktok_exc) from tiktok_exc
        available_store_ids = [
            str(store["store_id"])
            for store in stores
            if store.get("store_id") and store.get("is_gmv_max_available", True)
        ]
        if configured_store_ids:
            available_set = set(available_store_ids)
            return [store_id for store_id in configured_store_ids if store_id in available_set]
        return available_store_ids

    def _get_access_token(self) -> str:
        try:
            return self.configuration.oauth_credentials["data"]['data']["access_token"]
        except (KeyError, TypeError) as err:
            raise UserException("Configuration is improperly authorized, "
                                "could not get access token from OAuth Credentials. Response from TikTok : "
                                f"{self.configuration.oauth_credentials['data']['data'].get('message')}") from err

    def _get_advertiser_ids(self) -> List[str]:
        params = self.configuration.parameters
        if isinstance(params.get(KEY_ADVERTISER_ID, ""), str):
            advertiser_ids = comma_separated_values_to_list(params.get(KEY_ADVERTISER_ID, ""))
        else:
            advertiser_ids = params.get(KEY_ADVERTISER_ID, [])
        if not advertiser_ids:
            advertisers = self._tiktok_client.get_authorized_ad_accounts(
                self.configuration.oauth_credentials.appKey,
                self.configuration.oauth_credentials.appSecret)
            advertiser_ids = [str(ad_id['advertiser_id']) for ad_id in advertisers]

        return advertiser_ids

    @staticmethod
    def _normalize_table_name(user_defined_name: str) -> str:
        permitted_chars = string.digits + string.ascii_letters + '_' + "-"
        user_defined_name = user_defined_name.replace(".csv", "")
        cleaned_name = re.sub(f"[^{permitted_chars}]", "", user_defined_name)
        return f"{cleaned_name}.csv"

    def _get_report_date_range(self) -> Tuple[str, str]:

        params = self.configuration.parameters
        report_settings = params.get(KEY_REPORT_SETTINGS)
        date_from_str = report_settings.get(KEY_REPORT_SETTINGS_DATE_FROM)
        date_to_str = report_settings.get(KEY_REPORT_SETTINGS_DATE_TO)

        date_from = self._parse_date(date_from_str)
        date_to = self._parse_date(date_to_str)
        return date_from, date_to

    def _parse_date(self, date_to_parse: str) -> str:
        if date_to_parse.lower() in {"last", "lastrun", "last run"}:
            state = self.get_state_file()
            return state.get("last_run", "1997-01-01")
        try:
            parsed_date = dateparser.parse(date_to_parse).date().strftime(KEY_DATE_FORMAT)
        except (AttributeError, TypeError) as err:
            raise UserException(f"Failed to parse date {date_to_parse}") from err
        return parsed_date

    def _add_last_run_to_state(self) -> None:
        state = self.get_state_file()
        state["last_run"] = datetime.date.today().strftime(KEY_DATE_FORMAT)
        self.write_state_file(state)

    @staticmethod
    def create_sliced_file(outfile_name):
        if not os.path.exists(outfile_name):
            os.makedirs(outfile_name)

    @sync_action("loadAdvertiserIds")
    def fetch_advertiser_ids(self) -> List[SelectElement]:
        self._init_tiktok_client()
        ad_ids = self._tiktok_client.get_authorized_ad_accounts(self.configuration.oauth_credentials.appKey,
                                                                self.configuration.oauth_credentials.appSecret)

        return [
            SelectElement(value=str(ad_id['advertiser_id']),
                          label=f'{ad_id["advertiser_name"]} [{ad_id["advertiser_id"]}]')
            for ad_id in ad_ids]

    @sync_action("loadStoreIds")
    def fetch_store_ids(self) -> List[SelectElement]:
        self._init_tiktok_client()
        advertiser_ids = self._get_advertiser_ids()
        seen_ids = set()
        elements: List[SelectElement] = []
        for advertiser_id in advertiser_ids:
            try:
                stores = self._tiktok_client.get_gmv_max_stores(str(advertiser_id))
            except TikTokClientException as tiktok_exc:
                raise UserException(tiktok_exc) from tiktok_exc
            for store in stores:
                store_id = store.get("store_id")
                if not store_id or not store.get("is_gmv_max_available", True):
                    continue
                store_id_str = str(store_id)
                if store_id_str in seen_ids:
                    continue
                seen_ids.add(store_id_str)
                store_name = store.get("store_name") or store_id_str
                elements.append(SelectElement(value=store_id_str, label=f"{store_name} [{store_id_str}]"))
        return elements


if __name__ == "__main__":
    try:
        comp = Component()
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
