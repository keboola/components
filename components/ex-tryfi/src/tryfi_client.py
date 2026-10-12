"""
TryFi API Client for interacting with TryFi GraphQL API.
"""

import logging
from typing import Any, Dict, List, Optional

import requests
from keboola.component.exceptions import UserException


class TryFiClient:
    """Client for interacting with TryFi API."""

    BASE_URL = "https://api.tryfi.com"
    GRAPHQL_ENDPOINT = f"{BASE_URL}/graphql"
    LOGIN_ENDPOINT = f"{BASE_URL}/auth/login"
    USER_AGENT = "Keboola TryFi Extractor/1.0"

    def __init__(self, username: str, password: str):
        """
        Initialize TryFi API client.

        Args:
            username: TryFi account email
            password: TryFi account password
        """
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.USER_AGENT,
            "Content-Type": "application/json",
        })
        self._user_id: Optional[str] = None

    def authenticate(self) -> None:
        """
        Authenticate with TryFi API using POST to /auth/login.

        Raises:
            UserException: If authentication fails
        """
        login_data = {
            "email": self.username,
            "password": self.password
        }

        try:
            response = self.session.post(self.LOGIN_ENDPOINT, json=login_data, timeout=30)
            response.raise_for_status()

            data = response.json()
            self._user_id = data.get("userId")

            if not self._user_id:
                raise UserException("Authentication failed: No user ID returned")

            logging.info(f"Successfully authenticated with TryFi API (User ID: {self._user_id})")

        except requests.HTTPError as e:
            if e.response.status_code == 401:
                raise UserException("Authentication failed: Invalid email or password")
            else:
                raise UserException(f"Authentication failed: HTTP {e.response.status_code}")
        except requests.RequestException as e:
            raise UserException(f"Failed to connect to TryFi API: {str(e)}")

    def _execute_query(
        self,
        query: str,
        variables: Optional[Dict[str, Any]] = None,
        authenticated: bool = True
    ) -> Dict[str, Any]:
        """
        Execute a GraphQL query.

        Args:
            query: GraphQL query string
            variables: Query variables
            authenticated: Whether the query requires authentication

        Returns:
            Query response data

        Raises:
            UserException: If query execution fails
        """
        if authenticated and not self._user_id:
            raise UserException("Not authenticated. Call authenticate() first.")

        payload = {
            "query": query,
            "variables": variables or {}
        }

        try:
            response = self.session.post(self.GRAPHQL_ENDPOINT, json=payload, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as e:
            # Try to get more details from response
            try:
                error_detail = response.json()
                logging.error(f"GraphQL Error Response: {error_detail}")
                raise UserException(f"API request failed: {str(e)} - {error_detail}")
            except Exception:
                raise UserException(f"API request failed: {str(e)}")
        except requests.RequestException as e:
            raise UserException(f"API request failed: {str(e)}")

    def get_pets(self) -> List[Dict[str, Any]]:
        """
        Retrieve all pets associated with the account.

        Returns:
            List of pet data dictionaries

        Raises:
            UserException: If request fails
        """
        query = """
        fragment BreedDetails on Breed {
            __typename
            id
            name
        }

        fragment BasePetProfile on BasePet {
            id
            name
            homeCityState
            yearOfBirth
            monthOfBirth
            dayOfBirth
            gender
            weight
            isPurebred
            breed {
                ...BreedDetails
            }
        }

        fragment DeviceDetails on Device {
            __typename
            id
            moduleId
            info
        }

        fragment PetProfile on Pet {
            ...BasePetProfile
            chip {
                shortId
            }
            device {
                ...DeviceDetails
            }
        }

        fragment UserDetails on User {
            __typename
            id
            email
            firstName
            lastName
        }

        fragment UserFullDetails on User {
            __typename
            ...UserDetails
            userHouseholds {
                __typename
                household {
                    __typename
                    pets {
                        __typename
                        ...PetProfile
                    }
                }
            }
        }

        query {
            currentUser {
                ...UserFullDetails
            }
        }
        """

        response = self._execute_query(query)

        if "errors" in response:
            error_msg = response["errors"][0].get("message", "Unknown error")
            raise UserException(f"Failed to fetch pets: {error_msg}")

        current_user = response.get("data", {}).get("currentUser", {})
        pets = []

        # Extract pets from households
        for user_household in current_user.get("userHouseholds", []):
            household = user_household.get("household", {})
            household_pets = household.get("pets", [])
            pets.extend(household_pets)

        logging.info(f"Retrieved {len(pets)} pet(s) from TryFi API")
        return pets

    def get_pet_activity(self, pet_id: str) -> Dict[str, Any]:
        """
        Retrieve current activity data for a specific pet.

        Args:
            pet_id: Pet ID

        Returns:
            Dictionary with daily, weekly, and monthly activity summaries

        Raises:
            UserException: If request fails
        """
        query = """
        fragment ActivitySummaryDetails on ActivitySummary {
            __typename
            totalSteps
            stepGoal
            totalDistance
        }

        query {
            pet (id: "__PET_ID__") {
                dailyStat: currentActivitySummary (period: DAILY) {
                    ...ActivitySummaryDetails
                }
                weeklyStat: currentActivitySummary (period: WEEKLY) {
                    ...ActivitySummaryDetails
                }
                monthlyStat: currentActivitySummary (period: MONTHLY) {
                    ...ActivitySummaryDetails
                }
            }
        }
        """.replace("__PET_ID__", pet_id)

        response = self._execute_query(query, variables={})

        if "errors" in response:
            error_msg = response["errors"][0].get("message", "Unknown error")
            raise UserException(f"Failed to fetch activity for pet {pet_id}: {error_msg}")

        pet_data = response.get("data", {}).get("pet", {})

        logging.info(f"Retrieved activity summary for pet {pet_id}")
        return pet_data

    def get_pet_activity_history(self, pet_id: str, limit_days: int = 30) -> List[Dict[str, Any]]:
        """
        Retrieve historical daily activity data for a specific pet.

        Args:
            pet_id: Pet ID
            limit_days: Number of days to retrieve (max ~90)

        Returns:
            List of daily activity summaries

        Raises:
            UserException: If request fails
        """
        query = """
        fragment ActivitySummaryDetails on ActivitySummary {
            __typename
            totalSteps
            stepGoal
            totalDistance
            start
            end
        }

        query {
            pet (id: "__PET_ID__") {
                activitySummaryFeed(cursor: null, period: DAILY, limit: __LIMIT__) {
                    __typename
                    activitySummaries {
                        ...ActivitySummaryDetails
                    }
                }
            }
        }
        """.replace("__PET_ID__", pet_id).replace("__LIMIT__", str(limit_days))

        response = self._execute_query(query, variables={})

        if "errors" in response:
            error_msg = response["errors"][0].get("message", "Unknown error")
            raise UserException(f"Failed to fetch activity history for pet {pet_id}: {error_msg}")

        pet_data = response.get("data", {}).get("pet", {})
        feed_data = pet_data.get("activitySummaryFeed", {})
        activities = feed_data.get("activitySummaries", [])

        logging.info(f"Retrieved {len(activities)} daily activity record(s) for pet {pet_id}")
        return activities

    def test_connection(self) -> bool:
        """
        Test connection to TryFi API.

        Returns:
            True if connection is successful

        Raises:
            UserException: If connection test fails
        """
        try:
            self.authenticate()
            # Try to fetch pets to verify full API access
            self.get_pets()
            return True
        except Exception as e:
            raise UserException(f"Connection test failed: {str(e)}")
