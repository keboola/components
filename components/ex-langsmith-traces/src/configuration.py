from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional, Sequence, Tuple

from keboola.component.exceptions import UserException
from keboola.utils.date import parse_datetime_interval
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


class AdvancedSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")
    max_retries: int = 5
    feedback_batch_size: int = 200

    @field_validator("max_retries")
    @classmethod
    def retries_non_negative(cls, value: int) -> int:
        if value < 0:
            raise UserException("max_retries must be zero or positive")
        return value

    @field_validator("feedback_batch_size")
    @classmethod
    def feedback_batch_positive(cls, value: int) -> int:
        if value <= 0:
            raise UserException("feedback_batch_size must be a positive integer")
        return value


class Configuration(BaseModel):
    langsmith_api_key: str = Field(alias="#langsmith_api_key")
    langsmith_api_url: Optional[str] = None
    project_names: Optional[Sequence[str]] = None
    date_from: str = "7 days ago"
    date_to: Optional[str] = "now"
    advanced: AdvancedSettings = Field(default_factory=AdvancedSettings)

    @model_validator(mode="before")
    @classmethod
    def migrate_advanced(cls, values: Any) -> Any:
        data = dict(values)
        advanced_raw = dict(data.get("advanced")) if data.get("advanced") else {}

        for key in ("max_retries", "feedback_batch_size"):
            if key in data and key not in advanced_raw and data[key] is not None:
                advanced_raw[key] = data.pop(key)

        if advanced_raw:
            data["advanced"] = advanced_raw

        return data

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as exc:
            error_messages = [
                f"{'.'.join(str(piece) for piece in err['loc'])}: {err['msg']}"
                for err in exc.errors()
            ]
            raise UserException(f"Validation Error: {', '.join(error_messages)}")

    @field_validator("langsmith_api_key")
    @classmethod
    def api_key_must_exist(cls, value: str) -> str:
        if not value:
            raise UserException("LangSmith API key must be provided")
        return value

    @field_validator("project_names")
    @classmethod
    def project_names_must_not_be_empty(
        cls, value: Optional[Sequence[str]]
    ) -> Optional[Sequence[str]]:
        if value is not None and not any(name.strip() for name in value):
            raise UserException("Provide at least one non-empty project name or omit the field")
        return value

    @field_validator("date_from")
    @classmethod
    def date_from_not_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise UserException("Provide a start date or relative expression for date_from")
        return value.strip()

    @field_validator("date_to")
    @classmethod
    def normalize_date_to(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or "now"

    def projects(self) -> Iterable[str] | None:
        if self.project_names is None:
            return None
        return [name.strip() for name in self.project_names if name.strip()]

    def date_range(self) -> Tuple[datetime, Optional[datetime]]:
        start, end = parse_datetime_interval(self.date_from, self.date_to)
        return start, end

    @property
    def max_retries(self) -> int:
        return self.advanced.max_retries

    @property
    def feedback_batch_size(self) -> int:
        return self.advanced.feedback_batch_size
