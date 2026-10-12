"""
Template Component main class.

"""
import logging
import shutil

import boto3
from pynamodb.util import attribute_value_to_json
import json
from botocore.exceptions import ClientError, EndpointConnectionError
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
import os
import csv
from typing import Union

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException
from keboola.csvwriter import ElasticDictWriter

SHARD_ID_COLUMN_NAME = '_shard_id'
SEQUENCE_NUMBER_COLUMN_NAME = '_sequence_number'
EVENT_COLUMN_NAME = '_event_name'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = ['table', 'accessKeyId', '#secretAccessKey', 'regionName']
REQUIRED_IMAGE_PARS = []


def clean_dynamodb_record(record, shard_id):
    record_cleaned_data = None
    try:
        record_cleaned_data = {
            k: structures_to_json(attribute_value_to_json(v))
            for k, v in record['dynamodb']['NewImage'].items()
        }
    except KeyError:
        record_cleaned_data = {
            k: structures_to_json(attribute_value_to_json(v))
            for k, v in record['dynamodb']["Keys"].items()
        }
    finally:
        record_cleaned_data[SHARD_ID_COLUMN_NAME] = shard_id
        record_cleaned_data[SEQUENCE_NUMBER_COLUMN_NAME] = record['dynamodb']['SequenceNumber']
        record_cleaned_data[EVENT_COLUMN_NAME] = record["eventName"]
        return record_cleaned_data


def structures_to_json(obj):
    return json.dumps(obj) if isinstance(obj, (dict, list)) else obj


def intersection(lst1, lst2):
    return list(set(lst1) & set(lst2))


class Component(ComponentBase):
    """
        Extends base class for general Python components. Initializes the CommonInterface
        and performs configuration validation.

        For easier debugging the data folder is picked up by default from `../data` path,
        relative to working directory.

        If `debug` parameter is present in the `config.json`, the default logger is set to verbose DEBUG mode.
    """

    def __init__(self):
        super().__init__()
        self._max_shard_max_sequence = []
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)

        self.workers = 10
        self._start_time = time.time()
        self.client = None
        self._region_name = self.configuration.parameters.get('regionName')
        self._access_key_id = self.configuration.parameters.get('accessKeyId')
        self._secret_access_key = self.configuration.parameters.get('#secretAccessKey')
        self._table = self.configuration.parameters.get('table')
        if self.configuration.parameters.get('maxRuntime'):
            self._max_runtime = int(self.configuration.parameters.get('maxRuntime')) * 60
        else:
            self._max_runtime = 9999 * 60

        state_file = self.get_state_file()
        if state_file:
            self._max_shard_max_sequence = state_file['max_shard_max_sequence']

        # attributes from config override statefile values
        # if no attributes are set in config, we try to use attributes from statefile
        self._attributes_from_config = False  # is used to decide if there is need to filter records
        self._attributes = self.configuration.parameters.get('attributes')
        if not self._attributes:
            if state_file:
                try:
                    self._attributes = state_file['attributes']
                    logging.info(f'Processing attributes from last run: {self._attributes}')
                except KeyError:
                    logging.info('No attributes found in statefile. The component will try to store '
                                 'only found columns')
                    self._attributes = []
            else:
                self._attributes = []
        else:
            self._attributes = self._attributes.split(",")
            self._add_tech_attributes()
            logging.info(f'Processing attributes from configuration file: {self._attributes}')
            self._attributes_from_config = True
        self._result_columns = []

    def run(self):
        logging.info(f'Connecting to AWS Dynamo Streams into {self._table} table')
        self.client = self.get_client()
        try:
            streams = self.client.list_streams(TableName=self._table)
        except ClientError as e:
            raise UserException("Cannot list streams, please check your login credentials.") from e
        except EndpointConnectionError as e:
            raise UserException("Cannot connect to the endpoint URL. Please check your region name.") from e

        if len(streams['Streams']) != 1:
            try:
                cur_stream = streams['Streams'][0]
            except IndexError:
                raise UserException(f"No table named {self._table} found.")
            logging.warning(f"Found {len(streams['Streams'])} streams for table {self._table} - "
                            f"Using stream: {cur_stream}")

        table_stream = streams['Streams'][0]
        stream_arn = table_stream['StreamArn']
        stream_description = self.client.describe_stream(StreamArn=stream_arn)['StreamDescription']
        stream_shards = stream_description['Shards']

        result_table = self.create_out_table_definition(self._table, incremental=True)

        records_count = 0

        shard_ids = []
        for shard in stream_shards:
            shard_ids.append(shard["ShardId"])

        temp_path = os.path.join(self.tables_out_path, "temp")
        tables_out_path = os.path.join(self.tables_out_path, result_table.name)
        if not os.path.exists(temp_path):
            os.makedirs(temp_path)
        if not os.path.exists(tables_out_path):
            os.makedirs(tables_out_path)

        func = partial(self.produce, stream_arn, temp_path)

        with ThreadPoolExecutor(max_workers=self.workers) as executor:
            futures = {
                executor.submit(func, shard): shard for
                shard in stream_shards
            }
            for future in as_completed(futures):
                if future.exception():
                    logging.error(f"Could not fetch stream: {futures[future]}, reason: {future.exception()}")

                result = future.result()
                if result is not None:
                    records_count += future.result(result)

        if records_count in [0, None]:
            logging.info("Fetched no new records. Exiting.")
            shutil.rmtree(tables_out_path)
        else:

            tables_out_path = os.path.join(self.tables_out_path, result_table.name)

            tempfiles = [filename for filename in os.listdir(temp_path) if filename.startswith("shardId")]
            outfiles = [os.path.join(tables_out_path, filename) for filename in tempfiles]

            for file in tempfiles:
                filepath = os.path.join(temp_path, file)
                with open(filepath, 'r') as f:
                    csv_reader = csv.DictReader(f)
                    for column in csv_reader.fieldnames:
                        if column not in self._result_columns:
                            self._result_columns.append(column)

            for in_file, out_file in zip(tempfiles, outfiles):
                with ElasticDictWriter(out_file, self._result_columns) as csv_writer:
                    with open(os.path.join(temp_path, in_file), 'r') as f:
                        csv_reader = csv.DictReader(f)
                        for row in csv_reader:
                            csv_writer.writerow(row)

            result_table = self.create_out_table_definition(self._table,
                                                            incremental=True,
                                                            columns=csv_writer.fieldnames)

            logging.info(f'Fetched {records_count} records. '
                         f'Writing last sequence numbers and Shard IDs {self._max_shard_max_sequence} to the '
                         f'state file.')

            self.write_manifest(result_table)

        shutil.rmtree(temp_path)
        self.write_state_file({'max_shard_max_sequence': self._max_shard_max_sequence,
                               'attributes': self._attributes})

    def get_client(self):
        return boto3.client('dynamodbstreams',
                            region_name=self._region_name,
                            aws_access_key_id=self._access_key_id,
                            aws_secret_access_key=self._secret_access_key)

    def _add_tech_attributes(self) -> None:
        self._attributes.append(EVENT_COLUMN_NAME)
        self._attributes.append(SEQUENCE_NUMBER_COLUMN_NAME)
        self._attributes.append(SHARD_ID_COLUMN_NAME)

    def filter_records(self, record) -> dict:
        if not self._attributes_from_config:
            return record
        try:
            return {your_key: record[your_key] for your_key in self._attributes}
        except KeyError:
            common = intersection(list(record.keys()), self._attributes)
            return {your_key: record[your_key] for your_key in common}

    @staticmethod
    def make_shard_iter_params(stream_arn, shard_id, search_between):
        return {
            'StreamArn': stream_arn,
            'ShardId': shard_id,
            'ShardIteratorType': (
                'AFTER_SEQUENCE_NUMBER' if search_between else 'TRIM_HORIZON'
                # we are switching between two modes, in both of them records and shards are sorted by date
                # - TRIM_HORIZON returns iterator of all available records
                # - AFTER_SEQUENCE_NUMBER returns iterator from the next record after sequence number in shard
            )
        }

    def get_records(self, shard_id, iterator):
        result = self.client.get_records(ShardIterator=iterator)
        records = result["Records"]
        records_ = (clean_dynamodb_record(record, shard_id) for record in records)
        return records_, result

    def _max_runtime_reached(self) -> bool:
        if time.time() - self._start_time >= self._max_runtime:
            return True
        return False

    def produce(self, stream_arn: str, path: str, shard) -> Union[int, None]:

        while not self._max_runtime_reached():
            record_count = 0
            shard_id = shard['ShardId']
            table_path = os.path.join(path, shard_id)
            _last_sequence_number = None

            for last_shard in self._max_shard_max_sequence:
                if last_shard["shard_id"] == shard_id:
                    _last_sequence_number = last_shard["max_sequence_number"]

            with ElasticDictWriter(table_path, self._attributes, extrasaction='ignore') as csv_writer:
                csv_writer.writeheader()
                no_records_count = 0
                search_between = False

                if _last_sequence_number:
                    starting_sequence_nr = int(shard["SequenceNumberRange"]["StartingSequenceNumber"])
                    try:
                        ending_sequence_nr = int(shard["SequenceNumberRange"]["EndingSequenceNumber"])
                    except KeyError:
                        if int(_last_sequence_number) < starting_sequence_nr:
                            logging.info(f"Last processed sequence number is lower than staring sequence "
                                         f"number for {shard_id} component will fetch all data from this shard.")
                            search_between = False
                        else:
                            logging.info(f"{shard_id} is not closed yet. Component will fetch all data after "
                                         f"sequence number {_last_sequence_number}")
                            search_between = True
                        ending_sequence_nr = None

                    if ending_sequence_nr:
                        if starting_sequence_nr < int(_last_sequence_number) < ending_sequence_nr:
                            logging.info(f"{shard_id} is already closed. Component will fetch all records after "
                                         f"sequence number {_last_sequence_number}.")
                            search_between = True
                        else:
                            logging.info(f"{shard_id} is already closed and last processed sequence number is not "
                                         f"in this shard range. Component will skip this shard.")
                            return 0

                shard_iterator_params = self.make_shard_iter_params(stream_arn, shard_id, search_between)
                if search_between:
                    shard_iterator_params["SequenceNumber"] = str(_last_sequence_number)

                try:
                    shard_iterator = self.client.get_shard_iterator(**shard_iterator_params)['ShardIterator']
                except ClientError:
                    logging.info(
                        f"Could not get iterator for {shard_id}. Sequence {_last_sequence_number} does not "
                        f"belong in it.")
                    return 0

                # First, iterate through shard iterator
                records, result = self.get_records(shard_id, iterator=shard_iterator)
                for record in records:
                    filtered_record = self.filter_records(record)
                    csv_writer.writerow(filtered_record)
                    record_count += 1
                try:
                    # Second, use NextShardIterator from response to get more results
                    # Stop iterating after 100 consecutive empty records responses
                    while result["NextShardIterator"] and no_records_count < 100:
                        records, result = self.get_records(shard_id, iterator=result["NextShardIterator"])
                        if len(result["Records"]) == 0:
                            no_records_count += 1
                            continue
                        else:
                            for record in records:
                                filtered_record = self.filter_records(record)
                                csv_writer.writerow(filtered_record)
                                record_count += 1
                                no_records_count = 0
                except KeyError:
                    # KeyError is thrown when end of shard is reached and no "NextShardIterator" is present
                    pass

                if record_count > 0:
                    """
                    for attribute in csv_writer.fieldnames:
                        if attribute not in self._obtained_attributes:
                            self._obtained_attributes.append(attribute)
                    """
                    self._max_shard_max_sequence.append({
                        "shard_id": shard_id,
                        "max_sequence_number": str(filtered_record["_sequence_number"])
                    })
                logging.info(f"Fetched {record_count} records from {shard_id}.")
                return record_count
        else:
            logging.info("Max runtime reached, exiting thread.")


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = Component()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
