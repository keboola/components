import logging
from dataclasses import dataclass, field

from keboola.component.exceptions import UserException
from client import SageIntacctClient
from configuration import WriteMode


@dataclass
class WriteResult:
    total_processed: int = 0
    created: int = 0
    updated: int = 0
    failed: int = 0
    errors: list[dict] = field(default_factory=list)


class SageIntacctWriter:
    def __init__(
        self,
        client: SageIntacctClient,
        object_path: str,
        write_mode: WriteMode,
        key_field: str = "",
        batch_size: int = 100,
        continue_on_error: bool = False,
    ):
        self.client = client
        self.object_path = object_path
        self.write_mode = write_mode
        self.key_field = key_field
        self.batch_size = batch_size
        self.continue_on_error = continue_on_error

    def write_records(self, records: list[dict]) -> WriteResult:
        if not records:
            return WriteResult()

        result = WriteResult()

        for i in range(0, len(records), self.batch_size):
            chunk = records[i : i + self.batch_size]
            logging.info(f"Processing batch {i // self.batch_size + 1} ({len(chunk)} records)")

            try:
                if self.write_mode == WriteMode.create:
                    chunk_result = self._batch_create(chunk)
                else:
                    chunk_result = self._process_updates(chunk)
            except UserException as e:
                # Fatal error (auth failure, network error) — mark remaining records as failed and stop
                logging.error(f"Fatal error, aborting remaining batches: {e}")
                remaining = records[i:]
                result.total_processed += len(remaining)
                result.failed += len(remaining)
                result.errors.extend({"record": r, "error": str(e)} for r in remaining)
                break

            result.total_processed += chunk_result.total_processed
            result.created += chunk_result.created
            result.updated += chunk_result.updated
            result.failed += chunk_result.failed
            result.errors.extend(chunk_result.errors)

            # Stop early if there are failures and continue_on_error is disabled
            if chunk_result.failed > 0 and not self.continue_on_error:
                remaining = records[i + self.batch_size :]
                if remaining:
                    logging.info(f"Stopping early due to errors. {len(remaining)} records not processed.")
                break

        return result

    def _batch_create(self, records: list[dict]) -> WriteResult:
        """Batch POST with per-record error parsing."""
        unflattened = [self._unflatten_record(r) for r in records]
        result = WriteResult(total_processed=len(records))

        response = self.client.create_records_batch(self.object_path, unflattened)

        # Parse per-record results from batch response
        per_record_results = response.get("ia::result", [])
        if not isinstance(per_record_results, list):
            # Batch-level error — the entire batch failed
            if "ia::error" in per_record_results:
                error_info = per_record_results["ia::error"]
                error_msg = error_info.get("message", "Unknown error")
                details = error_info.get("details", [])
                if details:
                    detail_msgs = [d.get("message", "") for d in details]
                    error_msg = f"{error_msg}: {'; '.join(detail_msgs)}"
                for record in records:
                    result.failed += 1
                    result.errors.append({"record": record, "error": error_msg})
            else:
                # Unexpected format — treat as all success
                result.created = len(records)
            return result

        for i, item in enumerate(per_record_results):
            record = records[i] if i < len(records) else {}
            if "ia::error" in item:
                result.failed += 1
                error_info = item["ia::error"]
                error_msg = error_info.get("message", "Unknown error")
                details = error_info.get("details", [])
                if details:
                    detail_msgs = [d.get("message", "") for d in details]
                    error_msg = f"{error_msg}: {'; '.join(detail_msgs)}"
                result.errors.append({"record": record, "error": error_msg})
                logging.warning(f"Record {i + 1} failed: {error_msg}")
            else:
                result.created += 1

        return result

    def _process_updates(self, records: list[dict]) -> WriteResult:
        """Update records one by one using the key field."""
        result = WriteResult()

        for record in records:
            result.total_processed += 1
            key_value = record.get(self.key_field)

            if not key_value:
                result.failed += 1
                result.errors.append({"record": record, "error": f"Missing key field '{self.key_field}'"})
                logging.warning(f"Skipping record with missing key field '{self.key_field}'")
                continue

            # Remove key field from the data payload
            data = {k: v for k, v in record.items() if k != self.key_field}
            unflattened = self._unflatten_record(data)

            try:
                self.client.update_record(self.object_path, key_value, unflattened)
                result.updated += 1
            except UserException as e:
                result.failed += 1
                result.errors.append({"record": record, "error": str(e)})
                logging.warning(f"Failed to update record '{key_value}': {e}")

        return result

    @staticmethod
    def _unflatten_record(record: dict) -> dict:
        """Convert dot-notation keys (e.g. 'contactInfo.email1') into nested dicts."""
        result = {}

        for key, value in record.items():
            parts = key.split(".")
            current = result

            for part in parts[:-1]:
                if part not in current:
                    current[part] = {}
                current = current[part]

            current[parts[-1]] = value

        return result
