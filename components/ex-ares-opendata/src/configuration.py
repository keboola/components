from keboola.component.exceptions import UserException
from pydantic import BaseModel, ConfigDict, ValidationError


class Configuration(BaseModel):
    """The `parameters` of the configuration. Unknown keys are ignored: old configurations must keep running."""

    model_config = ConfigDict(extra="ignore")

    # Not used any more: the old host is gone. Kept only so the component can say so in the log.
    ares_url: str | None = None
    # The owner's decision: nobody gets the changed data silently. Must be ticked once per configuration.
    confirm_new_source: bool = False
    debug: bool = False

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as e:
            problems = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
            # `from None`: the chained error would print the input values
            raise UserException(f"Invalid configuration: {'; '.join(problems)}") from None
