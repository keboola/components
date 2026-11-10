from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Dict, List

from langsmith.schemas import Feedback, Run

_JSON_MAX_LENGTH = 15_000_000

RUN_COLUMNS: List[str] = [
    "id",
    "name",
    "run_type",
    "start_time",
    "end_time",
    "status",
    "error",
    "extra",
    "events",
    "inputs",
    "outputs",
    "parent_run_id",
    "manifest_id",
    "manifest_s3_id",
    "manifest",
    "session_id",
    "serialized",
    "reference_example_id",
    "reference_dataset_id",
    "total_tokens",
    "prompt_tokens",
    "prompt_token_details",
    "completion_tokens",
    "completion_token_details",
    "total_cost",
    "prompt_cost",
    "prompt_cost_details",
    "completion_cost",
    "completion_cost_details",
    "price_model_id",
    "first_token_time",
    "trace_id",
    "dotted_order",
    "last_queued_at",
    "feedback_stats",
    "parent_run_ids",
    "tags",
    "in_dataset",
    "app_path",
    "share_token",
    "trace_tier",
    "trace_first_received_at",
    "ttl_seconds",
    "trace_upgrade",
    "thread_id",
]


def _serialise_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, (list, dict)):
        payload = json.dumps(value, default=str)
        return payload[:_JSON_MAX_LENGTH]
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _serialise_mapping(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {key: _serialise_value(value) for key, value in payload.items()}


def run_to_row(run: Run) -> Dict[str, Any]:
    raw = dict(run)
    return _serialise_mapping(raw)


def feedback_to_row(feedback: Feedback) -> Dict[str, Any]:
    return dict(feedback)
