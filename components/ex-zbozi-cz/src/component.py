import csv
import logging
import os
from datetime import datetime
from typing import Dict, List

from keboola.component.base import ComponentBase
from keboola.component.dao import TableDefinition
from keboola.component.exceptions import UserException
from keboola.component.interface import register_csv_dialect
from keboola.utils.header_normalizer import DefaultHeaderNormalizer

from client import (ZboziCZAPIClient, ItemStatisticsReport, AGGREGATED_STATISTICS_RATE_LIMIT_REFRESH_PERIOD_SECONDS,
                    STATISTICS_BY_CATEGORY_RATE_LIMIT_REFRESH_PERIOD_SECONDS)
from dateutils import (DatetimePeriod, UnixTimestampPeriod, parse_period_specs_for_item_and_category_reports,
                       parse_period_specs_for_aggregated_reports, TIMEZONE)
from json_parser import FlattenJsonParser

# configuration variables
KEY_API_KEY = '#api_key'
KEY_SHOP_ID = 'shop_id'
KEY_REPORT_TYPE = 'report_type'
KEY_REPORT_PERIOD = 'report_period'
KEY_PERIOD_START = 'period_start'
KEY_PERIOD_END = 'period_end'
KEY_GRANULARITY = 'granularity'
KEY_GRANULARITY_AGG = 'granularity_agg'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = (KEY_SHOP_ID, KEY_API_KEY, KEY_REPORT_TYPE, KEY_REPORT_PERIOD)
REQUIRED_IMAGE_PARS = tuple()
REPORT_TYPES = ("shop_aggregated_statistics", "shop_statistics_by_category", "shop_item_statistics")

# Other constants
INPUT_CSV_DELIMETER = ';'
CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME = 'timestampFrom'
CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME = 'timestampTo'
INCREMENTAL_LOADING = True

KEBOOLA_COMPONENT_TIMEOUT_SECONDS = 60 * 60  # 1 hour
OVERHEAD_PER_FILE_SECONDS = 1  # expecting 1 second of overhead for each CSV file created


def raise_user_exception_if_timeout_expected(number_of_files: int, seconds_per_file: int):
    expected_time_needed_seconds = number_of_files * (seconds_per_file + OVERHEAD_PER_FILE_SECONDS)
    expected_time_minutes, expected_time_seconds = divmod(expected_time_needed_seconds, 60)
    expected_time_hours, expected_time_minutes = divmod(expected_time_minutes, 60)
    if expected_time_needed_seconds > KEBOOLA_COMPONENT_TIMEOUT_SECONDS:
        raise UserException(
            f"Expected time needed for extraction"
            f" ({expected_time_hours} hours {expected_time_minutes} minutes {expected_time_seconds} seconds)"
            f" is longer than the Keboola Component timeout period of 1 hour.")


class ZboziCZExtractorException(Exception):
    pass


class ZboziCZExtractor(ComponentBase):
    """
        Extends base class for general Python components. Initializes the CommonInterface
        and performs configuration validation.

        For easier debugging the data folder is picked up by default from `../data` path,
        relative to working directory.

        If `debug` parameter is present in the `config.json`, the default logger is set to verbose DEBUG mode.
    """

    def __init__(self):
        super().__init__()
        # Check for missing configuration parameters
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        self.params: dict = self.configuration.parameters  # just for convenience
        # Access global parameters in data/config.json
        shop_id: int = self.params[KEY_SHOP_ID]
        api_key: str = self.params[KEY_API_KEY]
        # Create API client instance
        self.client = ZboziCZAPIClient(shop_id, api_key)
        # Create header normalizer instance
        self.header_normalizer = DefaultHeaderNormalizer()
        # Register KBC CSV dialect
        register_csv_dialect()

    def run(self):
        """
        Main execution code
        """
        report_type: str = self.params[KEY_REPORT_TYPE]
        if report_type == "shop_aggregated_statistics":
            self.download_and_transform_shop_aggregated_statistics_report()
        elif report_type == "shop_statistics_by_category":
            self.download_and_transform_shop_statistics_by_category_report()
        elif report_type == "shop_item_statistics":
            self.download_and_transform_shop_item_statistics_report()
        else:
            raise UserException(f"Report type must be one of {', '.join(REPORT_TYPES)}.")

    def download_and_transform_shop_item_statistics_report(self):
        csv.register_dialect('zbozi.cz', delimiter=INPUT_CSV_DELIMETER)
        period_start: str = self.params[KEY_REPORT_PERIOD][KEY_PERIOD_START]
        period_end: str = self.params[KEY_REPORT_PERIOD][KEY_PERIOD_END]
        granularity: str = self.params[KEY_REPORT_PERIOD].get(KEY_GRANULARITY, None)
        primary_key = ('itemId', 'productId', 'categoryId',
                       CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME, CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME)

        incremental_loading: bool = INCREMENTAL_LOADING

        datetime_periods = parse_period_specs_for_item_and_category_reports(period_start, period_end, granularity)
        timestamp_from_str = datetime_periods[0].datetime_from.isoformat(timespec="seconds")
        timestamp_to_str = datetime_periods[-1].datetime_to.isoformat(timespec="seconds")

        period_list = [str(datetime_period) for datetime_period in datetime_periods]
        periods_str = ',\n'.join(period_list)

        logging.info(f'Downloading shop item statistics reports with {granularity} granularity'
                     f' within period {timestamp_from_str} to {timestamp_to_str} split into {len(period_list)} parts.')
        logging.debug(f' Downloading these these periods: \n{periods_str}.')

        output_table_definition: TableDefinition = self.create_out_table_definition('shop_item_stats.csv',
                                                                                    incremental=incremental_loading,
                                                                                    primary_key=list(primary_key),
                                                                                    is_sliced=True)

        os.makedirs(self.tables_in_path, exist_ok=True)
        os.makedirs(output_table_definition.full_path, exist_ok=True)

        unix_timestamp_periods = (datetime_period.to_unix_timestamp_period() for datetime_period in datetime_periods)
        item_statisitics_reports_batch = [
            ItemStatisticsReport(timestamp_from=unix_timestamp_period.timestamp_from,
                                 timestamp_to=unix_timestamp_period.timestamp_to)
            for unix_timestamp_period in unix_timestamp_periods
        ]

        for report_to_download in self.client.download_shop_item_statistics_reports_batch(
                item_statisitics_reports_batch):

            datetime_period = DatetimePeriod.from_unix_timestamp_period(
                UnixTimestampPeriod(timestamp_from=report_to_download.timestamp_from,
                                    timestamp_to=report_to_download.timestamp_to))

            timestamp_from_str = datetime_period.datetime_from.isoformat(timespec="seconds")
            timestamp_to_str = datetime_period.datetime_to.isoformat(timespec="seconds")

            input_table_definition: TableDefinition = self.create_in_table_definition(
                f'{report_to_download.request_id}.csv')

            logging.info(f'Download of item statistics report for the period from {timestamp_from_str}'
                         f' to {timestamp_to_str} started.')

            csv_byte_chunk_iterator = report_to_download.data

            with open(input_table_definition.full_path, 'wb') as f:
                for csv_byte_chunk in csv_byte_chunk_iterator:
                    if csv_byte_chunk:
                        f.write(csv_byte_chunk)
            logging.info(f'Download of item statistics report for the period from {timestamp_from_str}'
                         f' to {timestamp_to_str} was successful, transforming.')

            with open(input_table_definition.full_path, 'r') as in_f, \
                    open(output_table_definition.full_path +
                         f'/{report_to_download.request_id}.csv', 'w') as out_f:

                dict_reader = csv.DictReader(in_f, dialect='zbozi.cz')
                fieldnames = list(dict_reader.fieldnames) + [
                    CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME, CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME
                ]
                dict_writer = csv.DictWriter(out_f, dialect='kbc', fieldnames=fieldnames)
                # dict_writer.writeheader()
                for input_row in dict_reader:
                    processed_row = input_row | {
                        CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME: timestamp_from_str,
                        CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME: timestamp_to_str
                    }
                    dict_writer.writerow(processed_row)

            logging.info(f'Transformation of item statistics report for the period from {timestamp_from_str}'
                         f' to {timestamp_to_str} was successful.')

        output_table_definition.columns = self.header_normalizer.normalize_header(fieldnames)

        # Save table manifest (shop_item_stats.csv.manifest) from the tabledefinition
        self.write_manifest(output_table_definition)

        logging.info(f'Extraction of shop item statistics report with {granularity} granularity'
                     f' from {timestamp_from_str} to {timestamp_to_str} was successful.')

    def download_and_transform_shop_statistics_by_category_report(self):
        period_start: str = self.params[KEY_REPORT_PERIOD][KEY_PERIOD_START]
        period_end: str = self.params[KEY_REPORT_PERIOD][KEY_PERIOD_END]
        granularity: str = self.params[KEY_REPORT_PERIOD].get(KEY_GRANULARITY, None)
        primary_key = ('categoryId', CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME, CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME)

        incremental_loading: bool = INCREMENTAL_LOADING

        datetime_periods = parse_period_specs_for_item_and_category_reports(period_start, period_end, granularity)
        timestamp_from_str = datetime_periods[0].datetime_from.isoformat(timespec="seconds")
        timestamp_to_str = datetime_periods[-1].datetime_to.isoformat(timespec="seconds")

        logging.info(f'Going to attempt to extract shop statistics by category reports with {granularity} granularity'
                     f' from {timestamp_from_str} to {timestamp_to_str}.')
        raise_user_exception_if_timeout_expected(len(datetime_periods),
                                                 STATISTICS_BY_CATEGORY_RATE_LIMIT_REFRESH_PERIOD_SECONDS)

        output_table_definition: TableDefinition = self.create_out_table_definition('shop_stats_by_category.csv',
                                                                                    incremental=incremental_loading,
                                                                                    primary_key=list(primary_key),
                                                                                    is_sliced=True)

        os.makedirs(output_table_definition.full_path, exist_ok=True)
        flatten_json_parser = FlattenJsonParser()

        for datetime_period in datetime_periods:
            timestamp_from_str = datetime_period.datetime_from.isoformat(timespec="seconds")
            timestamp_to_str = datetime_period.datetime_to.isoformat(timespec="seconds")

            logging.info(f'Going to attempt to extract shop statistics by category report'
                         f' from {timestamp_from_str} to {timestamp_to_str}.')

            timestamp_period = datetime_period.to_unix_timestamp_period()
            response_dict = self.client.get_shop_statistics_by_category_report(timestamp_period.timestamp_from,
                                                                               timestamp_period.timestamp_to)
            data_dict = response_dict['data']
            flattened_data_dict: List[Dict] = flatten_json_parser.parse_data(data_dict)
            fieldnames = list(flattened_data_dict[0].keys()) + [
                CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME, CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME
            ]
            with open(
                    f'{output_table_definition.full_path}/'
                    f'from_{timestamp_period.timestamp_from}'
                    f'_to_{timestamp_period.timestamp_to}.csv', 'w') as out_f:
                dict_writer = csv.DictWriter(out_f, dialect='kbc', fieldnames=fieldnames)
                for row in flattened_data_dict:
                    row_with_timestamps = row | {
                        CSV_REPORT_TIMESTAMP_FROM_COLUMN_NAME: timestamp_from_str,
                        CSV_REPORT_TIMESTAMP_TO_COLUMN_NAME: timestamp_to_str
                    }
                    dict_writer.writerow(row_with_timestamps)

            logging.info(f'Shop statistics by category report'
                         f' from {timestamp_from_str} to {timestamp_to_str} successfully downloaded.')

        output_table_definition.columns = self.header_normalizer.normalize_header(fieldnames)
        # Save table manifest (shop_item_stats.csv.manifest) from the tabledefinition
        self.write_manifest(output_table_definition)

        logging.info(f'Extraction of shop statistics by category report with {granularity} granularity'
                     f' from {timestamp_from_str} to {timestamp_to_str} was successful.')

    def download_and_transform_shop_aggregated_statistics_report(self):
        period_start: str = self.params[KEY_REPORT_PERIOD][KEY_PERIOD_START]
        period_end: str = self.params[KEY_REPORT_PERIOD][KEY_PERIOD_END]
        try:
            granularity: str = self.params[KEY_REPORT_PERIOD][KEY_GRANULARITY_AGG]
        except KeyError:
            raise UserException(f'Granularity ("{KEY_GRANULARITY_AGG}") must be specified.')
        primary_key = ('startTimestamp', 'granularity')
        incremental_loading: bool = INCREMENTAL_LOADING
        output_table_definition: TableDefinition = self.create_out_table_definition('shop_aggregated_stats.csv',
                                                                                    incremental=incremental_loading,
                                                                                    primary_key=list(primary_key),
                                                                                    is_sliced=True)

        os.makedirs(output_table_definition.full_path, exist_ok=True)

        datetime_periods = parse_period_specs_for_aggregated_reports(period_start, period_end, granularity)

        total_timestamp_from_str = datetime_periods[0].datetime_from.isoformat(timespec="seconds")
        total_timestamp_to_str = datetime_periods[-1].datetime_to.isoformat(timespec="seconds")

        logging.info(f'Going to attempt to extract shop aggregated statistics reports with {granularity} granularity'
                     f' from {total_timestamp_from_str} to {total_timestamp_to_str}.')
        raise_user_exception_if_timeout_expected(len(datetime_periods),
                                                 AGGREGATED_STATISTICS_RATE_LIMIT_REFRESH_PERIOD_SECONDS)

        flatten_json_parser = FlattenJsonParser()

        for datetime_period in datetime_periods:
            timestamp_period = datetime_period.to_unix_timestamp_period()
            timestamp_from_str = datetime_period.datetime_from.isoformat(timespec="seconds")
            timestamp_to_str = datetime_period.datetime_to.isoformat(timespec="seconds")

            logging.info(
                f'Going to attempt to extract aggregated shop statistics part report with {granularity} granularity'
                f' from {timestamp_from_str} to {timestamp_to_str}.')

            os.makedirs(self.tables_out_path, exist_ok=True)

            response_dict = self.client.get_shop_aggregated_statistics_report(
                timestamp_from=timestamp_period.timestamp_from,
                timestamp_to=timestamp_period.timestamp_to,
                granularity=granularity)

            data_dict = response_dict['data']
            flattened_data_dict: List[Dict] = flatten_json_parser.parse_data(data_dict)
            fieldnames = list(flattened_data_dict[0].keys()) + ['granularity']
            with open(
                    f'{output_table_definition.full_path}/'
                    f'from_{timestamp_period.timestamp_from}'
                    f'_to_{timestamp_period.timestamp_to}.csv', 'w') as out_f:
                dict_writer = csv.DictWriter(out_f, dialect='kbc', fieldnames=fieldnames)
                for row in flattened_data_dict:
                    start_timestamp = datetime.fromtimestamp(row['startTimestamp'],
                                                             tz=TIMEZONE).isoformat(timespec="seconds")
                    row_transformed = row | {'granularity': granularity, 'startTimestamp': start_timestamp}
                    dict_writer.writerow(row_transformed)

                logging.info(f'Extraction of aggregated shop statistics part with {granularity} granularity'
                             f' from {timestamp_from_str} to {timestamp_to_str} was successful.')

        output_table_definition.columns = self.header_normalizer.normalize_header(fieldnames)
        # Save table manifest (shop_item_stats.csv.manifest) from the tabledefinition
        self.write_manifest(output_table_definition)

        logging.info(f'Extraction of aggregated shop statistics with {granularity} granularity'
                     f' from {total_timestamp_from_str} to {total_timestamp_to_str} was successful.')


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = ZboziCZExtractor()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
