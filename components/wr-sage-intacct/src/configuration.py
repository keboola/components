from enum import Enum

from keboola.component.exceptions import UserException
from pydantic import BaseModel, Field, ValidationError, ConfigDict


class WriteMode(str, Enum):
    create = "create"
    update = "update"


class FieldMapping(BaseModel):
    source_column: str
    destination_field: str


class Authorization(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    client_id: str = Field(alias="#client_id", default="")
    client_secret: str = Field(alias="#client_secret", default="")
    username: str = ""
    entity: str = ""


class Configuration(BaseModel):
    authorization: Authorization = Field(default_factory=Authorization)
    endpoint: str = ""
    write_mode: WriteMode = WriteMode.create
    key_field: str = ""
    field_mapping: list[FieldMapping] = Field(default_factory=list)
    batch_size: int = Field(default=100, ge=1, le=500)
    continue_on_error: bool = False
    debug: bool = False  # Handled by ComponentBase

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as e:
            error_messages = [f"{err['loc'][0]}: {err['msg']}" for err in e.errors()]
            raise UserException(f"Validation Error: {', '.join(error_messages)}")

    def validate_for_run(self):
        if not self.endpoint:
            raise UserException("Endpoint is required.")
        if not self.field_mapping:
            raise UserException("At least one field mapping is required.")
        blank = [fm.source_column for fm in self.field_mapping if not fm.destination_field]
        if blank:
            raise UserException(f"The following columns have no destination field mapped: {', '.join(blank)}")
        if self.write_mode == WriteMode.update and not self.key_field:
            raise UserException("Key field is required for update mode.")
