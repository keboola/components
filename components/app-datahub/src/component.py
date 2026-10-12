"""
Template Component main class.

"""
import _csv
import csv
import logging
import sys
from datetime import datetime
from collections import defaultdict
import json
from json.decoder import JSONDecodeError
from typing import Tuple, List, Optional

from definitions import jobs_and_requirements
from client import DataHubClient, DataHubClientException
from logging_helper import LoggingTqdm

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from utils import get_dataset_urn


# the following is an override for _csv.Error: field larger than field limit (131072)
# source: https://stackoverflow.com/questions/15063936/csv-error-field-larger-than-field-limit-131072
maxInt = sys.maxsize

while True:
    # decrease the maxInt value by factor 10
    # as long as the OverflowError occurs.
    try:
        csv.field_size_limit(maxInt)
        logging.debug(f"CSV max field size is set to {maxInt}.")
        break
    except OverflowError:
        maxInt = int(maxInt / 10)

# configuration variables
DATAHUB_TOKEN = '#datahub_token'
SERVER_ADDRESS = "server_address"
TAGS = 'tags'
JOBS = 'jobs'
DEPRECATED_IN = 'deprecated_in'
EXCLUDE_DEV_BRANCH_DATA = 'exclude_dev_branch_data'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [DATAHUB_TOKEN, SERVER_ADDRESS]


class Component(ComponentBase):

    def __init__(self):
        super().__init__()
        self.client = None
        self.input_tables = None
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        params = self.configuration.parameters
        self.datahub_token = params.get(DATAHUB_TOKEN)
        self.server_address = str(params.get(SERVER_ADDRESS))
        self.tags = params.get(TAGS)
        self.jobs = params.get(JOBS)

        if params.get(DEPRECATED_IN):
            self.deprecated_in = params.get(DEPRECATED_IN)
        else:
            self.deprecated_in = 90
        self.exclude_dev_branch_data = params.get(EXCLUDE_DEV_BRANCH_DATA, False)
        self.sys_time = datetime.now()
        self.current_time_unix = int(datetime.timestamp(self.sys_time)) * 1000

    def run(self):
        """
        Main execution code
        """

        self.input_tables = self.get_input_tables_definitions()
        self.check_required_jobs(self.input_tables)
        selected_jobs = [k for k, v in self.jobs.items() if v is True]
        logging.info(f"Selected jobs: {selected_jobs}")

        try:
            self.client = DataHubClient(self.server_address, self.datahub_token, self.current_time_unix)
        except DataHubClientException as e:
            raise UserException(f"Cannot initialize DataHub client: {e}") from e

        self.client.create_keboola_logo()

        if any((self.jobs.get("properties"), self.jobs.get("schema"), self.jobs.get("tags"))):
            table = self.get_input_table_definition_by_name("table-level-metadata.csv")
            if self.detect_input_table_type(table)[0] == "table-level-metadata.csv":
                with open(table.full_path, mode='r') as f:
                    self.process_table_level_metadata(f)
            else:
                raise UserException("Mapped table is not in format that is required for processing selected jobs.")

        if self.jobs.get("data_lineage", {}):
            # Lineage job requires three tables to work
            try:
                table_orchestrations_v2 = self.get_input_table_definition_by_name("orchestrations_v2.csv")
                table_datajob = self.get_input_table_definition_by_name("datajob.csv")
                table_dataset = self.get_input_table_definition_by_name("dataset.csv")
            except ValueError as e:
                raise UserException("Data Lineage requires orchestrations_v2.csv, datajob.csv and dataset.csv "
                                    "to work.") from e

            self.emit_datajob(table_datajob, table_orchestrations_v2)
            self.emit_dataset(table_dataset)

    def check_required_jobs(self, input_tables) -> None:
        """
        Raises UserException when encountered with not matching data or unsupported job type.
        """
        required_jobs = [k for k, v in self.jobs.items() if v is True]
        available_tables = []
        supported_jobs = []
        unsupported_jobs = []
        missing_columns_by_table = {}

        for table in input_tables:
            table_type, missing_columns = self.detect_input_table_type(table)
            if table_type is None:
                raise UserException(
                    f"Unknown table format detected in table inputs: {table.name}. "
                    f"Missing columns: {missing_columns}. "
                    f"Needed columns are: {jobs_and_requirements[table.name]['required_cols']}")
            if missing_columns:
                missing_columns_by_table[table.name] = missing_columns
                logging.error(f"Table '{table.name}' is missing columns: {missing_columns}")
            available_tables.append(table_type)

        for table in available_tables:
            for job in jobs_and_requirements[table]["available_jobs"]:
                supported_jobs.append(job)

        for job in required_jobs:
            if job not in supported_jobs:
                unsupported_jobs.append(job)

        if unsupported_jobs or missing_columns_by_table:
            raise UserException(f"Cannot process job(s) of type(s): {unsupported_jobs} "
                                f"Available jobs based on data in your inputs: {set(supported_jobs)}\n"
                                f"Missing columns: {missing_columns_by_table}")

    @staticmethod
    def detect_input_table_type(table) -> Tuple[Optional[str], List[str]]:
        """Returns table type as string and list of missing columns if all required columns of specific table type
        are present. Otherwise, returns None as table type and the list of missing columns."""
        table_type = table.name
        missing_columns = []
        if table_type in jobs_and_requirements:
            present_columns = [x.lower() for x in table.columns]
            required_columns = jobs_and_requirements[table_type]["required_cols"]
            missing_columns = [col for col in required_columns if col not in present_columns]

            if not missing_columns:
                return table_type, missing_columns
        return None, missing_columns

    def process_table_level_metadata(self, table):
        lines = int(len(table.readlines()) - 1)
        table.seek(0)
        reader = csv.DictReader(table)
        row_nr = 1

        try:
            for row in LoggingTqdm(reader, total=lines):

                if not self.exclude_dev_branch_data or (row["is_default"].lower() == "true"
                                                        and self.exclude_dev_branch_data):
                    dataset_urn = get_dataset_urn(row['project_name'], row['bucket_name'], row['name'])
                    logging.debug(f"Processing dataset with urn: {dataset_urn}")
                    if self.jobs["properties"]:
                        self.client.emit_properties(row, dataset_urn)
                    if self.jobs["schema"]:
                        self.client.emit_schema(row, dataset_urn)
                    if self.jobs["tags"]:
                        self.client.emit_tags(row, self.tags, dataset_urn)
                    # Emitting component_type is done in client.emit_datajob method which works with datajob.csv
                    row_nr += 1
                else:
                    logging.info(f"Row with id {row['id']} skipped due to exclude dev branch data being set to true.")
        except _csv.Error as e:
            raise UserException(f"CSV error for table {table.name}, please check field sizes of "
                                f"row {row_nr + 1}. "
                                f"Max field size = {csv.field_size_limit(sys.maxsize)}") from e
        logging.info("Finished processing table table level metadata.")

    @staticmethod
    def make_lineage_dict(table_datajob):
        d = defaultdict(dict)
        with open(table_datajob.full_path, mode='r') as f:
            reader = csv.DictReader(f)
            row_nr = 1
            try:
                for row in reader:
                    # TODO: HOW TO PROPERLY HANDLE ORCHESTRATION_ID?
                    orchestration_id = row["orchestration_id"] if row["orchestration_id"] else "123"
                    config_id = row["config_id"]
                    d[orchestration_id][config_id] = {
                        "config_name": row["config_name"],
                        "config_description": row["config_description"],
                        "config_created": row["config_created"],
                        "config_component_type": row["config_component_type"],
                        "config_is_deleted": row["config_is_deleted"],
                        "mode": row["mode"],
                        "continue_on_failure": row["continue_on_failure"],
                        "enabled": row["enabled"],
                        "phase_index": row["phase_index"],
                        "config_depends_on": row["config_depends_on"],
                        "phase_id": row["phase_id"]
                    }

                for _orchestration_id in d:
                    for config_id in d[_orchestration_id]:
                        try:
                            res = json.loads(d[_orchestration_id][config_id]["config_depends_on"])
                            d[_orchestration_id][config_id]["config_depends_on"] = list(
                                map(int, res))
                        except (JSONDecodeError, ValueError):
                            d[_orchestration_id][config_id]["config_depends_on"] = []
                    row_nr += 1
            except _csv.Error as e:
                raise UserException(f"CSV error for table {table_datajob.name}, please check field sizes of "
                                    f"row {row_nr + 1}. "
                                    f"Max field size = {csv.field_size_limit(sys.maxsize)}") from e
            return d

    def need_to_emit_component_type_tag(self) -> bool:
        emit_component_type_tag = False
        if self.jobs.get("tags"):
            if "component_type" in self.tags:
                emit_component_type_tag = True
                logging.info("The component will emit component_type tag for DataJobs.")

        return emit_component_type_tag

    def emit_datajob(self, datajob_table, orchestrations_v2_table):
        with open(orchestrations_v2_table.full_path, mode='r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                self.client.emit_dataflow(row)
            logging.info("Finished processing DataFlow.")

        emit_component_type_tag = self.need_to_emit_component_type_tag()

        d = self.make_lineage_dict(datajob_table)
        for orchestration_id in d:
            subset = (d[str(orchestration_id)])
            sorted_dict = {k: v for k, v in sorted(subset.items(), key=lambda item: item[1].get('phase_index', ''))}
            for config_id in sorted_dict:
                row = (d[str(orchestration_id)][config_id])
                self.client.emit_datajob(row, orchestration_id, config_id=config_id, emit_tags=emit_component_type_tag)
        logging.info("Finished processing DataJobs.")

    def emit_dataset(self, dataset_table):
        batch = defaultdict(list)

        with open(dataset_table.full_path, mode='r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                batch[row["config_id"]].append(row)

        for config_id, batch in batch.items():
            # process each batch of rows with the same config_id
            try:
                self.client.emit_dataset(batch)
            except DataHubClientException as e:
                logging.error(f"Error occured when processing the following batch: {batch}")
                raise UserException(e) from e
        logging.info("Finished processing DataSets.")


"""
        Main entrypoint
"""
if __name__ == "__main__":
    LOGGER = logging.getLogger(__name__)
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
