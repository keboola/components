from keboola.http_client import HttpClient

from requests.exceptions import HTTPError
import time


class TempoIoClientError(Exception):
    pass


class TempoIoClient:
    def __init__(self, token):
        self.token = token
        self.limit = 50
        default_header = {
            'accept': 'application/json',
            'content': 'application/json',
            'Authorization': f'Bearer {token}'
        }
        default_params = {
            'limit': self.limit
        }

        baseurl = "https://api.tempo.io/4/"
        self.client = HttpClient(baseurl, default_http_header=default_header, default_params=default_params)
        self.teams = set()

    def get_teams(self):
        params = {
            "offset": 0
        }
        while True:
            try:
                r = self.client.get_raw("teams", params=params)
                r.raise_for_status()
                metadata = r.json().get("metadata")
                results = r.json().get("results")
                for result in results:
                    d = {
                        'id': result["id"],
                        'name': result["name"],
                        'summary': result["summary"],
                        'lead_account_id': result["lead"]["accountId"],
                        'program': result["program"],
                        'links': result["links"]
                    }
                    self.teams.add(result["id"])
                    yield d

                if not metadata.get("next"):
                    break
                params["offset"] += self.limit

            except HTTPError as e:
                if r.status_code == 401:
                    raise TempoIoClientError("Received 401 status code, please check API token.")
                raise TempoIoClientError("There was an error while fetching data for Teams endpoint.") from e

    def get_team_members(self):
        """Uses self.teams variable to iterate through all fetched teams."""

        if len(self.teams) == 0:
            raise TempoIoClientError("The component cannot fetch team members since teams were not fetched.")

        for team_id in self.teams:
            r = self.client.get_raw(f"team-memberships/team/{team_id}")
            r.raise_for_status()
            results = r.json().get("results")
            for result in results:
                d = {
                    "team_id": team_id,
                    "team_name": result["team"]["name"],
                    "account_id": result["member"]["accountId"],
                    "role_id": result["role"]["id"],
                    "role_name": result["role"]["name"],
                    "commitment_percent": result["commitmentPercent"]
                }
                yield d

    def get_worklogs(self, params):
        params["offset"] = 0
        while True:
            try:
                r = self.client.get_raw("worklogs", params=params)
                r.raise_for_status()
                metadata = r.json().get("metadata")
                results = r.json().get("results")

                for result in results:
                    d = {
                        'tempo_worklog_id': result["tempoWorklogId"],
                        'issue_id': result["issue"]["id"],
                        'time_spent_seconds': result["timeSpentSeconds"],
                        'billable_seconds': result["billableSeconds"],
                        'start_date': result["startDate"],
                        'start_time': result["startTime"],
                        'description': result["description"],
                        'created_at': result["createdAt"],
                        'updated_at': result["updatedAt"],
                        'author_account_id': result["author"]["accountId"],
                        'attributes': result["attributes"]["values"]
                    }
                    yield d

                if not metadata.get("next"):
                    break
                params["offset"] += self.limit
                time.sleep(0.5)

            except HTTPError as e:
                raise TempoIoClientError("There was an error while fetching data for Worklogs endpoint.") from e
