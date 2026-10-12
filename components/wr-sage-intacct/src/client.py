import logging
import time
from dataclasses import dataclass

import requests
from keboola.component.exceptions import UserException


@dataclass
class SageIntacctClientConfig:
    client_id: str
    client_secret: str
    username: str
    access_token: str | None = None
    entity: str | None = None


class SageIntacctClient:
    def __init__(self, config: SageIntacctClientConfig):
        self.client_id = config.client_id
        self.client_secret = config.client_secret
        self.username = config.username
        self._entity = config.entity
        self._access_token = config.access_token
        self._session = requests.Session()
        self._base_url = "https://api.intacct.com/ia/api/v1"

        if not self._access_token:
            self._authenticate()

    def _authenticate(self):
        logging.info("Authenticating with Sage Intacct API using client credentials")
        token_url = "https://api.intacct.com/ia/api/v1/oauth2/token"

        payload = {
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "username": self.username,
        }

        try:
            response = self._session.post(token_url, data=payload, timeout=30)
            response.raise_for_status()

            token_data = self._parse_json_response(response)
            self._access_token = token_data.get("access_token")

            logging.info("Successfully authenticated with Sage Intacct")

        except requests.exceptions.HTTPError as e:
            error_body = self._get_error_details(e, e.response)
            raise UserException(f"Authentication failed: {error_body}")
        except requests.exceptions.RequestException as e:
            raise UserException(f"Authentication failed: {str(e)}")

    def _get_error_details(self, exception: Exception, response: requests.Response | None) -> str:
        """Extract detailed error information from response."""
        error_msg = str(exception)
        if response is None:
            return error_msg

        try:
            error_body = response.json()
            return f"{error_msg}\n\nAPI Response: {error_body}"
        except Exception:
            return f"{error_msg}\n\nAPI Response: {response.text}"

    def _parse_json_response(self, response: requests.Response) -> dict:
        """Safely parse JSON response with user-friendly error handling."""
        try:
            return response.json()
        except Exception as e:
            raise UserException(
                f"Failed to parse JSON response from Sage Intacct API. "
                f"The API returned invalid JSON data. "
                f"Status code: {response.status_code}. "
                f"Response preview: {response.text[:200]}"
            ) from e

    def _make_request(self, method: str, endpoint: str, allow_422: bool = False, **kwargs) -> requests.Response:
        if not self._access_token:
            self._authenticate()

        url = f"{self._base_url}{endpoint}"
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self._access_token}"
        if self._entity:
            headers["X-IA-API-Param-Entity"] = self._entity

        max_retries = 3

        for attempt in range(max_retries):
            try:
                response = self._session.request(method, url, headers=headers, timeout=60, **kwargs)

                # Handle auth errors - refresh token and retry
                if response.status_code == 401:
                    logging.info("Access token expired, refreshing...")
                    self._authenticate()
                    headers["Authorization"] = f"Bearer {self._access_token}"
                    continue

                # Handle rate limiting - wait and retry
                if response.status_code == 429:
                    try:
                        retry_after = min(int(response.headers.get("Retry-After", 60)), 300)
                    except (ValueError, TypeError):
                        retry_after = 60
                    logging.warning(f"Rate limited. Waiting {retry_after} seconds...")
                    time.sleep(retry_after)
                    continue

                # Allow 422 for batch operations with per-record error handling
                if allow_422 and response.status_code == 422:
                    return response

                # Raise for other HTTP errors (4xx, 5xx)
                response.raise_for_status()
                return response

            except requests.exceptions.RequestException as e:
                # Last attempt - fail with detailed error
                if attempt == max_retries - 1:
                    response_obj = getattr(e, "response", None)
                    error_details = self._get_error_details(e, response_obj)
                    raise UserException(f"API request failed after {max_retries} attempts: {error_details}")

                # Not last attempt - wait with exponential backoff and retry
                logging.warning(
                    f"Request failed (attempt {attempt + 1}/{max_retries}): {e}. Retrying in {2**attempt}s..."
                )
                time.sleep(2**attempt)

        # Should never reach here
        raise UserException("API request failed: max retries exceeded")

    def list_objects(self) -> list[str]:
        logging.info("Fetching list of Sage Intacct objects from model API")

        response = self._make_request("GET", "/services/core/model")
        data = self._parse_json_response(response)
        results = data.get("ia::result", [])

        objects = [
            item["apiObject"].removeprefix("objects/")
            for item in results
            if item.get("apiObject")
            and item.get("type", "") in ["rootObject", "ownedObject", "object"]
            and (
                "POST" in item.get("httpMethods", "")
                or "PUT" in item.get("httpMethods", "")
                or "PATCH" in item.get("httpMethods", "")
            )
        ]

        logging.info(f"Found {len(objects)} objects from model API")
        return objects

    def get_object_fields(self, object_path: str) -> dict[str, dict]:
        """Get object fields with metadata. Returns dict {field_name: {type, readOnly, required}}."""
        logging.info(f"Fetching field definitions for object: {object_path}")

        params = {"name": object_path, "schema": "true"}
        response = self._make_request("GET", "/services/core/model", params=params)
        data = self._parse_json_response(response)

        result = data.get("ia::result", {})
        fields = {}

        # Top-level fields
        self._collect_fields(result.get("fields", {}), fields, prefix="")

        # Group fields (e.g. customerAccountHealth.healthScore)
        for group_name, group_data in result.get("groups", {}).items():
            self._collect_fields(group_data.get("fields", {}), fields, prefix=f"{group_name}.")
            # Refs within groups (e.g. contacts.billTo.id)
            for ref_name, ref_data in group_data.get("refs", {}).items():
                self._collect_fields(ref_data.get("fields", {}), fields, prefix=f"{group_name}.{ref_name}.")

        # Top-level refs (e.g. parent.id, term.id)
        for ref_name, ref_data in result.get("refs", {}).items():
            self._collect_fields(ref_data.get("fields", {}), fields, prefix=f"{ref_name}.")

        return fields

    @staticmethod
    def _collect_fields(field_defs: dict, target: dict, prefix: str) -> None:
        """Extract field metadata from a fields dict into target with optional prefix."""
        for field_name, field_info in field_defs.items():
            if field_name.startswith("ia::"):
                continue
            target[f"{prefix}{field_name}"] = {
                "type": field_info.get("type", "string"),
                "readOnly": field_info.get("readOnly", False) or not field_info.get("mutable", True),
                "required": field_info.get("required", False),
            }

    def list_entities(self) -> list[dict]:
        query_payload = {
            "object": "company-config/entity",
            "start": 1,
            "size": 1000,
            "fields": ["id", "name"],
        }

        # temporarily clear the entity to list all
        saved_entity = self._entity
        self._entity = ""
        try:
            response = self._make_request("POST", "/services/core/query", json=query_payload)
        finally:
            self._entity = saved_entity
        data = self._parse_json_response(response)
        results = data.get("ia::result", [])

        logging.info(f"Found {len(results)} entities")
        return results

    def create_record(self, object_path: str, data: dict) -> dict:
        """Create a single record via POST /objects/{object_path}."""
        logging.debug(f"POST /objects/{object_path} payload: {data}")
        response = self._make_request("POST", f"/objects/{object_path}", json=data)
        return self._parse_json_response(response)

    def update_record(self, object_path: str, record_key: str, data: dict) -> dict:
        """Update a single record via PATCH /objects/{object_path}/{record_key}."""
        logging.debug(f"PATCH /objects/{object_path}/{record_key} payload: {data}")
        response = self._make_request("PATCH", f"/objects/{object_path}/{record_key}", json=data)
        return self._parse_json_response(response)

    def create_records_batch(self, object_path: str, records: list[dict]) -> dict:
        """Create multiple records in a single batch POST request.

        Returns the full response dict including ia::result (list of per-record results)
        and ia::meta with totalSuccess/totalError counts.
        Does not raise on 422 — partial failures are expected in batch mode.
        """
        logging.debug(f"POST /objects/{object_path} batch payload ({len(records)} records): {records}")
        response = self._make_request("POST", f"/objects/{object_path}", json=records, allow_422=True)
        return self._parse_json_response(response)
