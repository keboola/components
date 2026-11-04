from keboola.component.exceptions import UserException
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Configuration(BaseModel):
    """The `parameters` of the configuration. Required values fail the run before any work starts."""

    model_config = ConfigDict(populate_by_name=True)

    # ID of the source table in the shared data project, e.g. `in.c-ex-currency.rates`
    dataset: str = Field(min_length=1)

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as e:
            problems = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
            raise UserException(f"Invalid configuration: {'; '.join(problems)}") from None


class SourceProject(BaseModel):
    """The stack parameters that point to the shared data project the rates are copied from."""

    model_config = ConfigDict(populate_by_name=True)

    storage_url: str
    storage_token: str = Field(alias="#storage_token")
