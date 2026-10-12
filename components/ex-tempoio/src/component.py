import csv
import logging

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException
from keboola.utils import parse_datetime_interval

from tempoio.client import TempoIoClient
from tempoio.definitions import table_mappings

# configuration variables
KEY_API_TOKEN = '#api_token'
KEY_INCREMENTAL = 'incremental'
KEY_FROM = 'updated_from'
KEY_DATASETS = 'datasets'
KEY_FILTERS = 'additional_filters'
KEY_PROJECT_IDS = 'project_id'
KEY_ISSUE_IDS = 'issue_id'
KEY_SYNC_OPTIONS = 'sync_options'
KEY_USE_FILTERS = 'use_additional_filters'
KEY_DESTINATION = 'destination'

# list of mandatory parameters => if some is missing,
# component will fail with readable message on initialization.
REQUIRED_PARAMETERS = [KEY_API_TOKEN, KEY_DATASETS]
REQUIRED_IMAGE_PARS = []


def str_to_int_list(str_val):
    return [int(num) for num in str_val.split(",")]


class Component(ComponentBase):
    def __init__(self):
        super().__init__()
        self.filters_set = False
        self.increment = None
        self.client = None
        self.issue_ids = None
        self.project_ids = None
        self.from_param = None

    def run(self):
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        params = self.configuration.parameters
        token = params.get(KEY_API_TOKEN, False)
        self.increment = params.get(KEY_DESTINATION).get(KEY_INCREMENTAL, False)

        datasets = params.get(KEY_DATASETS)

        self.from_param = params.get(KEY_SYNC_OPTIONS).get(KEY_FROM, {})
        if self.from_param:
            self.filters_set = True

        if params.get(KEY_SYNC_OPTIONS).get(KEY_USE_FILTERS, False):
            self.project_ids = params.get(KEY_SYNC_OPTIONS).get(KEY_FILTERS).get(KEY_PROJECT_IDS, {})
            self.issue_ids = params.get(KEY_SYNC_OPTIONS).get(KEY_FILTERS).get(KEY_ISSUE_IDS, {})
            self.filters_set = True
        else:
            logging.info("No filters have been set. The component will do a full load.")

        self.client = TempoIoClient(token=token)
        if "teams" in datasets:
            self.process_teams()
            if "team_members" in datasets:
                if self.client.teams:
                    self.process_team_members()
        if "worklogs" in datasets:
            self.process_worklogs()

    def process_team_members(self):
        definitions = table_mappings["team_members"]
        table = self.create_out_table_definition("team_members.csv", incremental=self.increment,
                                                 primary_key=definitions["primary_key"])

        with open(table.full_path, 'wt', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=definitions["fieldnames"])
            writer.writeheader()
            for entry in self.client.get_team_members():
                writer.writerow(entry)
        self.write_manifest(table)
        logging.info("Finished processing Team members")

    def process_teams(self):
        definitions = table_mappings["teams"]
        table = self.create_out_table_definition("teams.csv", incremental=self.increment,
                                                 primary_key=definitions["primary_key"])

        with open(table.full_path, 'wt', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=definitions["fieldnames"])
            writer.writeheader()
            for team in self.client.get_teams():
                writer.writerow(team)
        self.write_manifest(table)
        logging.info("Finished processing Teams")

    def process_worklogs(self):
        params = {}
        if self.filters_set:
            if self.from_param:
                dt_str_from, dt_str_to = parse_datetime_interval(self.from_param, "now", strformat='%Y-%m-%d')
                params["from"] = dt_str_from
                params["to"] = dt_str_to
                logging.info(f"Following time filters applied: from {dt_str_from}, to: {dt_str_to}")
            else:
                logging.info("Parameter from is not specified. The component will ignore time filtering.")
            if self.project_ids:
                params["projectId"] = str_to_int_list(self.project_ids)
                logging.info(f"Project filter applied: {params['projectId']}")
            if self.issue_ids:
                params["issueId"] = str_to_int_list(self.issue_ids)
                logging.info(f"Issues filter applied: {params['issueId']}")

        definitions = table_mappings["worklogs"]
        table = self.create_out_table_definition("worklog.csv", incremental=self.increment,
                                                 primary_key=definitions["primary_key"])

        with open(table.full_path, 'wt', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=definitions["fieldnames"])
            writer.writeheader()
            for worklog in self.client.get_worklogs(params=params):
                writer.writerow(worklog)
        self.write_manifest(table)
        logging.info("Finished processing Worklogs")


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
