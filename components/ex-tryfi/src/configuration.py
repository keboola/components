import logging
from typing import Literal

from keboola.component.exceptions import UserException
from pydantic import BaseModel, Field, ValidationError, field_validator


class Configuration(BaseModel):
    """Configuration for TryFi extractor component."""

    username: str = Field(min_length=1, description="TryFi account email")
    password: str = Field(alias="#password", min_length=1, description="TryFi account password")
    extraction_type: Literal["pets", "activity", "activity_history"] = Field(
        default="pets",
        description="Type of data to extract"
    )
    days_limit: int = Field(
        default=30,
        description="Number of days of history to retrieve for activity_history (max ~90)",
        ge=1,
        le=90
    )
    incremental: bool = Field(
        default=False,
        description="Use incremental loading"
    )
    debug: bool = Field(default=False, description="Enable debug logging")

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as e:
            error_messages = [f"{err['loc'][0]}: {err['msg']}" for err in e.errors()]
            raise UserException(f"Validation Error: {', '.join(error_messages)}")

        if self.debug:
            logging.debug("Component will run in Debug mode")

    @field_validator("username")
    def username_must_be_valid_email(cls, v):
        """Validate username is a valid email format."""
        if "@" not in v:
            raise UserException("Username must be a valid email address")
        return v
