"""
TryFi Extractor Component main class.
"""

import csv
import logging
from datetime import datetime

from keboola.component.base import ComponentBase, sync_action
from keboola.component.dao import BaseType, ColumnDefinition
from keboola.component.exceptions import UserException

from configuration import Configuration
from tryfi_client import TryFiClient


class Component(ComponentBase):
    """
    TryFi Extractor Component for extracting pet data from TryFi API.

    Supports extracting:
    - Pet information (basic details, location, device info)
    - Daily activity data (steps, distance, rest duration)
    - Position history (GPS coordinates over time)
    """

    def __init__(self):
        super().__init__()
        self.config: Configuration = None
        self.client: TryFiClient = None

    def run(self):
        """Main execution code for extracting data from TryFi API."""
        # Load and validate configuration
        self.config = Configuration(**self.configuration.parameters)

        # Initialize TryFi client
        self.client = TryFiClient(
            username=self.config.username,
            password=self.config.password
        )

        # Authenticate
        logging.info("Authenticating with TryFi API...")
        self.client.authenticate()

        # Extract data based on extraction type
        if self.config.extraction_type == "pets":
            self._extract_pets()
        elif self.config.extraction_type == "activity":
            self._extract_activity()
        elif self.config.extraction_type == "activity_history":
            self._extract_activity_history()
        else:
            raise UserException(f"Unsupported extraction type: {self.config.extraction_type}")

    def _extract_pets(self):
        """Extract pet information and save to output table."""
        logging.info("Extracting pet information...")

        # Fetch pets from API
        pets = self.client.get_pets()

        if not pets:
            logging.warning("No pets found for this account")
            return

        # Define schema for pets table
        schema = {
            "pet_id": ColumnDefinition(data_types=BaseType.string(), primary_key=True),
            "name": ColumnDefinition(data_types=BaseType.string()),
            "breed_id": ColumnDefinition(data_types=BaseType.string()),
            "breed_name": ColumnDefinition(data_types=BaseType.string()),
            "gender": ColumnDefinition(data_types=BaseType.string()),
            "weight": ColumnDefinition(data_types=BaseType.float()),
            "year_of_birth": ColumnDefinition(data_types=BaseType.integer()),
            "month_of_birth": ColumnDefinition(data_types=BaseType.integer()),
            "home_city_state": ColumnDefinition(data_types=BaseType.string()),
            "daily_goal": ColumnDefinition(data_types=BaseType.integer()),
            "activity_streak_start": ColumnDefinition(data_types=BaseType.timestamp()),
            "device_id": ColumnDefinition(data_types=BaseType.string()),
            "device_model_id": ColumnDefinition(data_types=BaseType.string()),
            "device_battery": ColumnDefinition(data_types=BaseType.integer()),
            "device_operation_mode": ColumnDefinition(data_types=BaseType.string()),
            "device_is_on": ColumnDefinition(data_types=BaseType.string()),
            "device_is_lost": ColumnDefinition(data_types=BaseType.string()),
            "device_last_report_time": ColumnDefinition(data_types=BaseType.timestamp()),
            "current_place_name": ColumnDefinition(data_types=BaseType.string()),
            "current_place_address": ColumnDefinition(data_types=BaseType.string()),
            "current_latitude": ColumnDefinition(data_types=BaseType.float()),
            "current_longitude": ColumnDefinition(data_types=BaseType.float()),
            "current_location_timestamp": ColumnDefinition(data_types=BaseType.timestamp()),
            "extracted_at": ColumnDefinition(data_types=BaseType.timestamp()),
        }

        # Create output table
        out_table = self.create_out_table_definition(
            name="pets.csv",
            destination="out.c-tryfi.pets",
            schema=schema,
            incremental=self.config.incremental,
            has_header=True,
        )

        # Write data to CSV
        with open(out_table.full_path, mode="wt", encoding="utf-8", newline="") as out_file:
            writer = csv.DictWriter(out_file, fieldnames=out_table.column_names)
            writer.writeheader()

            for pet in pets:
                row = self._flatten_pet_data(pet)
                writer.writerow(row)

        # Save manifest
        self.write_manifest(out_table)

        logging.info(f"Successfully extracted {len(pets)} pet(s)")

    def _extract_activity(self):
        """Extract current activity data for all pets."""
        logging.info("Extracting activity data...")

        # Fetch pets first
        pets = self.client.get_pets()

        if not pets:
            logging.warning("No pets found for this account")
            return

        # Define schema for activity table
        schema = {
            "pet_id": ColumnDefinition(data_types=BaseType.string(), primary_key=True),
            "pet_name": ColumnDefinition(data_types=BaseType.string()),
            "period": ColumnDefinition(data_types=BaseType.string(), primary_key=True),
            "total_steps": ColumnDefinition(data_types=BaseType.integer()),
            "step_goal": ColumnDefinition(data_types=BaseType.integer()),
            "total_distance": ColumnDefinition(data_types=BaseType.float()),
            "extracted_at": ColumnDefinition(data_types=BaseType.timestamp()),
        }

        # Create output table
        out_table = self.create_out_table_definition(
            name="activity.csv",
            destination="out.c-tryfi.activity",
            schema=schema,
            incremental=self.config.incremental,
            has_header=True,
        )

        # Write data to CSV
        with open(out_table.full_path, mode="wt", encoding="utf-8", newline="") as out_file:
            writer = csv.DictWriter(out_file, fieldnames=out_table.column_names)
            writer.writeheader()

            total_records = 0
            for pet in pets:
                pet_id = pet.get("id")
                pet_name = pet.get("name")

                # Fetch activity for this pet
                activity_data = self.client.get_pet_activity(pet_id)

                # Write daily, weekly, and monthly stats
                for period in ["dailyStat", "weeklyStat", "monthlyStat"]:
                    stat = activity_data.get(period, {})
                    if stat:
                        row = {
                            "pet_id": pet_id,
                            "pet_name": pet_name,
                            "period": period.replace("Stat", "").upper(),
                            "total_steps": stat.get("totalSteps"),
                            "step_goal": stat.get("stepGoal"),
                            "total_distance": stat.get("totalDistance"),
                            "extracted_at": datetime.now().isoformat(),
                        }
                        writer.writerow(row)
                        total_records += 1

        # Save manifest
        self.write_manifest(out_table)

        logging.info(f"Successfully extracted {total_records} activity record(s)")

    def _extract_activity_history(self):
        """Extract historical daily activity data for all pets."""
        logging.info("Extracting activity history...")

        days_limit = self.config.days_limit
        logging.info(f"Retrieving last {days_limit} days of activity history")

        # Fetch pets first
        pets = self.client.get_pets()

        if not pets:
            logging.warning("No pets found for this account")
            return

        # Define schema for activity history table
        schema = {
            "pet_id": ColumnDefinition(data_types=BaseType.string(), primary_key=True),
            "pet_name": ColumnDefinition(data_types=BaseType.string()),
            "date": ColumnDefinition(data_types=BaseType.date(), primary_key=True),
            "total_steps": ColumnDefinition(data_types=BaseType.integer()),
            "step_goal": ColumnDefinition(data_types=BaseType.integer()),
            "total_distance": ColumnDefinition(data_types=BaseType.float()),
            "extracted_at": ColumnDefinition(data_types=BaseType.timestamp()),
        }

        # Create output table
        out_table = self.create_out_table_definition(
            name="activity_history.csv",
            destination="out.c-tryfi.activity_history",
            schema=schema,
            incremental=self.config.incremental,
            has_header=True,
        )

        # Write data to CSV
        with open(out_table.full_path, mode="wt", encoding="utf-8", newline="") as out_file:
            writer = csv.DictWriter(out_file, fieldnames=out_table.column_names)
            writer.writeheader()

            total_records = 0
            for pet in pets:
                pet_id = pet.get("id")
                pet_name = pet.get("name")

                # Fetch activity history for this pet
                activities = self.client.get_pet_activity_history(pet_id, days_limit)

                for activity in activities:
                    # Extract date from start timestamp
                    start_time = activity.get("start")
                    activity_date = start_time.split("T")[0] if start_time else None

                    row = {
                        "pet_id": pet_id,
                        "pet_name": pet_name,
                        "date": activity_date,
                        "total_steps": activity.get("totalSteps"),
                        "step_goal": activity.get("stepGoal"),
                        "total_distance": activity.get("totalDistance"),
                        "extracted_at": datetime.now().isoformat(),
                    }
                    writer.writerow(row)
                    total_records += 1

        # Save manifest
        self.write_manifest(out_table)

        logging.info(f"Successfully extracted {total_records} daily activity record(s)")

    def _flatten_pet_data(self, pet: dict) -> dict:
        """
        Flatten nested pet data structure for CSV output.

        Args:
            pet: Pet data dictionary from API

        Returns:
            Flattened dictionary suitable for CSV writing
        """
        device = pet.get("device") or {}
        breed = pet.get("breed") or {}
        current_location = pet.get("currentLocation") or {}
        current_place = device.get("currentPlace") or {}

        return {
            "pet_id": pet.get("id"),
            "name": pet.get("name"),
            "breed_id": breed.get("id"),
            "breed_name": breed.get("name"),
            "gender": pet.get("gender"),
            "weight": pet.get("weight"),
            "year_of_birth": pet.get("yearOfBirth"),
            "month_of_birth": pet.get("monthOfBirth"),
            "home_city_state": pet.get("homeCityState"),
            "daily_goal": pet.get("dailyGoal"),
            "activity_streak_start": pet.get("activityStreakStart"),
            "device_id": device.get("id"),
            "device_model_id": device.get("modelId"),
            "device_battery": device.get("battery"),
            "device_operation_mode": device.get("operationMode"),
            "device_is_on": str(device.get("isOn", False)),
            "device_is_lost": str(device.get("isLost", False)),
            "device_last_report_time": device.get("lastReportTime"),
            "current_place_name": current_place.get("name"),
            "current_place_address": current_place.get("address"),
            "current_latitude": current_location.get("latitude"),
            "current_longitude": current_location.get("longitude"),
            "current_location_timestamp": current_location.get("timestamp"),
            "extracted_at": datetime.now().isoformat(),
        }

    @sync_action("testConnection")
    def test_connection(self):
        """
        Test connection to TryFi API.

        This sync action validates credentials and API connectivity.
        """
        logging.info("Testing connection to TryFi API...")

        # Load configuration
        config = Configuration(**self.configuration.parameters)

        # Initialize and test client
        client = TryFiClient(username=config.username, password=config.password)
        client.test_connection()

        logging.info("Connection test successful")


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
