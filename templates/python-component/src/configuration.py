from keboola.component.exceptions import UserException
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Configuration(BaseModel):
    """The `parameters` of the configuration. Required values fail the run before any work starts."""

    model_config = ConfigDict(populate_by_name=True)

    # Secrets use the `#` prefix in config.json and in the schema, so Keboola encrypts them.
    # A secret that is required would be `api_token: str = Field(alias="#api_token")`.
    greeting: str
    repeat: int = Field(default=1, ge=1)
    debug: bool = False

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as e:
            problems = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
            # `from None`: the chained error would print the input values, secrets included
            raise UserException(f"Invalid configuration: {'; '.join(problems)}") from None
