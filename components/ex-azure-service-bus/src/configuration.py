"""Typed configuration models for keboola.ex-azure-service-bus (Task 2).

Keboola merges the config-root (auth) parameters and the config-row (source /
limits / body / destination / advanced) parameters into a single flat
``parameters`` dict, so ``Configuration`` extends ``AuthConfiguration`` rather
than nesting it. Each sub-section is its own model so later modules (client,
entity, receiver, output, ...) can depend on a narrow, self-documenting slice
instead of the whole configuration.
"""

import logging
import re
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Self

from keboola.component.exceptions import UserException
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

logger = logging.getLogger(__name__)

_TABLE_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?$")


class AuthType(StrEnum):
    CONNECTION_STRING = "connection_string"
    SERVICE_PRINCIPAL = "service_principal"


class EntityType(StrEnum):
    QUEUE = "queue"
    SUBSCRIPTION = "subscription"


class SubQueue(StrEnum):
    NONE = "none"
    DEAD_LETTER = "dead_letter"
    TRANSFER_DEAD_LETTER = "transfer_dead_letter"


class SettlementMode(StrEnum):
    COMPLETE = "complete"
    DEFER_COMMIT = "defer_commit"
    RECEIVE_AND_DELETE = "receive_and_delete"
    PEEK = "peek"

    @property
    def is_destructive(self) -> bool:
        return self is not SettlementMode.PEEK


class FetchMode(StrEnum):
    INCREMENTAL_FETCH = "incremental_fetch"
    FULL_FETCH = "full_fetch"


class BodyFormat(StrEnum):
    TEXT = "text"
    BASE64 = "base64"
    JSON_FLATTEN = "json_flatten"


class UnreadablePolicy(StrEnum):
    DEAD_LETTER = "dead_letter"
    LEAVE = "leave"
    FAIL = "fail"


class LoadType(StrEnum):
    INCREMENTAL_LOAD = "incremental_load"
    FULL_LOAD = "full_load"


class PrimaryKey(StrEnum):
    SEQUENCE_NUMBER = "sequence_number"
    MESSAGE_ID = "message_id"
    SOURCE_ENTITY_SEQUENCE_NUMBER = "source_entity_sequence_number"

    @property
    def columns(self) -> list[str]:
        if self is PrimaryKey.SOURCE_ENTITY_SEQUENCE_NUMBER:
            return ["source_entity", "sequence_number"]
        return [self.value]


class AuthConfiguration(BaseModel):
    """The config-root auth block, identical to the sibling writer's, plus the optional row-level
    ``#row_connection_string``.

    Kept separate from ``Configuration`` so sync actions that only need auth
    (e.g. the root ``testConnection``) can build a partial model straight from
    the merged ``parameters`` dict without the row fields being required.

    The row key has its own name because the platform merges row parameters over root ones, so a key
    shared with the root would replace it instead of overriding it in the component.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    auth_type: AuthType = AuthType.CONNECTION_STRING
    connection_string: str = Field("", alias="#connection_string")
    tenant_id: str = ""
    client_id: str = ""
    client_secret: str = Field("", alias="#client_secret")
    fully_qualified_namespace: str = ""
    row_connection_string: str = Field("", alias="#row_connection_string")

    def __init__(self, **data: Any) -> None:
        try:
            super().__init__(**data)
        except ValidationError as e:
            located = [(".".join(str(part) for part in err["loc"]) or "configuration", err) for err in e.errors()]
            message = "Validation Error: " + ", ".join(f"{loc}: {err['msg']}" for loc, err in located)
            raise UserException(message) from e

    @field_validator("row_connection_string", mode="before")
    @classmethod
    def _normalise_row_connection_string(cls, value: Any) -> Any:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else value

    @property
    def uses_row_connection_string(self) -> bool:
        return bool(self.row_connection_string)

    @property
    def effective_auth_type(self) -> AuthType:
        return AuthType.CONNECTION_STRING if self.uses_row_connection_string else self.auth_type

    @property
    def effective_connection_string(self) -> str:
        return self.row_connection_string if self.uses_row_connection_string else self.connection_string

    @model_validator(mode="after")
    def _validate_auth(self) -> Self:
        if self.uses_row_connection_string:
            return self
        if self.auth_type == AuthType.CONNECTION_STRING and not self.connection_string:
            raise ValueError("`#connection_string` is required for connection_string auth.")
        if self.auth_type == AuthType.SERVICE_PRINCIPAL:
            required = {
                "tenant_id": self.tenant_id,
                "client_id": self.client_id,
                "#client_secret": self.client_secret,
                "fully_qualified_namespace": self.fully_qualified_namespace,
            }
            missing = [name for name, value in required.items() if not value]
            if missing:
                raise ValueError(f"Service principal auth requires: {', '.join(missing)}.")
        return self


_ROOT_CREDENTIAL_FIELDS = {
    AuthType.CONNECTION_STRING: ("#connection_string",),
    AuthType.SERVICE_PRINCIPAL: ("tenant_id", "client_id", "#client_secret", "fully_qualified_namespace"),
}


def has_no_credentials(parameters: Mapping[str, Any]) -> bool:
    """Neither a row key nor any credential field of the selected root auth type is filled in. An
    unknown ``auth_type`` or a non-string credential is not this case: ``AuthConfiguration`` reports it."""

    def filled(key: str) -> bool:
        value = parameters.get(key)
        return value is not None and (not isinstance(value, str) or bool(value.strip()))

    if filled("#row_connection_string"):
        return False
    try:
        auth_type = AuthType(parameters.get("auth_type") or AuthType.CONNECTION_STRING)
    except ValueError:
        return False
    return not any(filled(key) for key in _ROOT_CREDENTIAL_FIELDS[auth_type])


class SourceConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    entity_type: EntityType
    queue_name: str | None = None
    topic_name: str | None = None
    subscription_name: str | None = None
    sub_queue: SubQueue = SubQueue.NONE
    session_enabled: bool = False
    settlement_mode: SettlementMode = SettlementMode.COMPLETE
    fetch_mode: FetchMode = FetchMode.INCREMENTAL_FETCH
    idle_timeout_seconds: int = Field(10, ge=1, le=300)


class LimitsConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    max_messages: int = Field(0, ge=0)
    stop_at_job_start: bool = True


class BodyConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    body_format: BodyFormat = BodyFormat.TEXT
    unreadable_body: UnreadablePolicy = UnreadablePolicy.DEAD_LETTER


class DestinationConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    table_name: str = ""
    load_type: LoadType = LoadType.INCREMENTAL_LOAD
    primary_key: PrimaryKey = PrimaryKey.SEQUENCE_NUMBER

    @property
    def incremental(self) -> bool:
        return self.load_type is LoadType.INCREMENTAL_LOAD


# Defaults of an unset ``advanced`` section. Measured on released 0.2.0 (Standard namespace in West Europe,
# read from a US client, complete mode): batch 100 with prefetch 1 reads 20 msg/s, with prefetch 50 about
# 250 msg/s (prefetch 100: 460 msg/s, but 201 messages of 240 KB stay locked about 24 s of the 60 s lock;
# prefetch 50 stays within the lock budget). No SDK thread runs for prefetch >= 1. receive_and_delete
# keeps prefetch 1 unless it is set explicitly (see ``Configuration.default_prefetch``).
DEFAULT_BATCH_SIZE = 100
DEFAULT_PREFETCH_COUNT = 50
# An entity with a max delivery count up to this reads with prefetch 1 unless Prefetch Count is chosen.
LOW_MAX_DELIVERY_COUNT = 2


class AdvancedConfig(BaseModel):
    """The ``advanced`` section: ignored (model defaults) unless ``advanced_options`` is on.
    ``max_duration_seconds`` defaults to 3000 -- below the platform's default one-hour job timeout,
    leaving time for the import (the component is not told the job timeout)."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    max_duration_seconds: int = Field(3000, ge=60, le=43200)
    batch_size: int = Field(DEFAULT_BATCH_SIZE, ge=1, le=5000)
    prefetch_count: int = Field(DEFAULT_PREFETCH_COUNT, ge=1, le=1000)
    recovery_wait_seconds: int = Field(0, ge=0, le=330)


class SourceSelection(BaseModel):
    """A row's ``source`` block as ``listSubscriptions`` reads it: the form may still be half filled
    in, so only ``topic_name`` is typed and every other key is ignored."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    topic_name: str | None = None


class SyncActionConfiguration(AuthConfiguration):
    """Partial model for ``listSubscriptions`` (spec §5.4): the auth block plus the selected topic of
    a possibly partial ``source``, never a validated row."""

    source: SourceSelection | None = None

    @property
    def topic_name(self) -> str | None:
        return self.source.topic_name if self.source is not None else None


class EntityConfiguration(AuthConfiguration):
    """Auth plus the row's validated, normalised ``source``: what every action that opens the entity
    needs. ``previewMessages`` (spec §5.4) validates only this, so a half-edited unrelated field -- an
    invalid table name, a batch size out of range -- never blocks it; the other sections are ignored.
    ``Configuration`` extends it, so a run and the sync action read the source identically."""

    source: SourceConfig

    @model_validator(mode="after")
    def _normalise_source(self) -> Self:
        source = self.source
        if source.entity_type is EntityType.QUEUE:
            if not source.queue_name:
                raise ValueError("`source.queue_name` is required when `entity_type` is `queue`.")
            source.topic_name = None
            source.subscription_name = None
        else:
            missing = [
                name
                for name, value in (("topic_name", source.topic_name), ("subscription_name", source.subscription_name))
                if not value
            ]
            if missing:
                raise ValueError(f"`source.{missing[0]}` is required when `entity_type` is `subscription`.")
            source.queue_name = None

        if source.settlement_mode is not SettlementMode.PEEK:
            source.fetch_mode = FetchMode.INCREMENTAL_FETCH
        if source.sub_queue is not SubQueue.NONE:
            source.session_enabled = False
        return self


class Configuration(EntityConfiguration):
    """The full row configuration: root auth fields, the row's source and its other sections."""

    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    body: BodyConfig = Field(default_factory=BodyConfig)
    destination: DestinationConfig = Field(default_factory=DestinationConfig)
    advanced: AdvancedConfig = Field(default_factory=AdvancedConfig)
    advanced_options: bool = False
    # Set once per run by ``note_entity_max_delivery_count``: the entity's max delivery count when it is known
    # and at most LOW_MAX_DELIVERY_COUNT, else None.
    _low_max_delivery_count: int | None = PrivateAttr(default=None)

    def prefetch_chosen(self) -> bool:
        """True when the user picked Prefetch Count: set in Advanced Options and not equal to the form default
        (the form saves every default, so the default value cannot be told from a choice)."""
        if "prefetch_count" not in self.advanced.model_fields_set:
            return False
        return self.advanced.prefetch_count != DEFAULT_PREFETCH_COUNT

    def note_entity_max_delivery_count(self, max_delivery_count: int | None) -> None:
        """Tell the configuration the entity's max delivery count (None when unknown). A low one makes a stop
        dangerous: the abandoned buffered messages spend delivery attempts and go to the dead-letter queue."""
        low = max_delivery_count is not None and max_delivery_count <= LOW_MAX_DELIVERY_COUNT
        self._low_max_delivery_count = max_delivery_count if low else None

    @property
    def low_max_delivery_count(self) -> int | None:
        """The entity's low max delivery count, or None (high, unknown, a mode that never abandons, or a sub-queue)."""
        if self.source.settlement_mode not in (SettlementMode.COMPLETE, SettlementMode.DEFER_COMMIT):
            return None  # receive_and_delete never abandons; peek has its own prefetch-1 profile
        if self.source.sub_queue is not SubQueue.NONE:
            return None  # a sub-queue message is not dead-lettered again
        return self._low_max_delivery_count

    def prefetch_lowered_for_delivery_count(self) -> bool:
        """True when the prefetch is 1 only because the entity has a low max delivery count."""
        return self.low_max_delivery_count is not None and not self.prefetch_chosen()

    def default_prefetch(self) -> int:
        """The prefetch an unset Advanced section gets in this mode: 1 for receive_and_delete."""
        if self.source.settlement_mode is SettlementMode.RECEIVE_AND_DELETE:
            return 1
        return DEFAULT_PREFETCH_COUNT

    def receive_prefetch(self) -> int:
        """The prefetch the receiver opens with: capped at ``max_messages`` so the buffer cannot hold
        (and a stop cannot abandon) more messages than the run may read."""
        prefetch = 1 if self.prefetch_lowered_for_delivery_count() else self.advanced.prefetch_count
        max_messages = self.limits.max_messages
        return min(prefetch, max_messages) if max_messages > 0 else prefetch

    def max_buffered(self) -> int:
        """The most messages the local buffer can hold: ``receive_prefetch() + 1``. The SDK grants link
        credit ``prefetch_count + 1`` and pyamqp asks the broker for more only when the credit reaches 0."""
        return self.receive_prefetch() + 1

    @model_validator(mode="before")
    @classmethod
    def _apply_advanced_gate(cls, data: Any) -> Any:
        """While ``advanced_options`` is off the ``advanced`` section is dropped before it is validated,
        so a stale out-of-range or malformed value cannot fail the run and the defaults apply. A value
        that is not a boolean is left to the field validation to report."""
        if not isinstance(data, dict) or "advanced" not in data:
            return data
        try:
            enabled = TypeAdapter(bool).validate_python(data.get("advanced_options", False))
        except ValidationError:
            return data
        if enabled:
            return data
        return {key: value for key, value in data.items() if key != "advanced"}

    @model_validator(mode="after")
    def _refuse_unsafe(self) -> Self:
        source = self.source
        if source.settlement_mode is SettlementMode.RECEIVE_AND_DELETE:
            prefetch = self.advanced.prefetch_count
            if "prefetch_count" not in self.advanced.model_fields_set:
                self.advanced.prefetch_count = 1
            elif prefetch == DEFAULT_PREFETCH_COUNT:
                # The form saves every schema default once Advanced Options is on, so the default value
                # cannot be told from a choice: treat it as "not chosen".
                logger.info(
                    "Prefetch Count %d is the form default; Delete On Receive reads with 1.", DEFAULT_PREFETCH_COUNT
                )
                self.advanced.prefetch_count = 1
            elif prefetch > 1:
                raise ValueError(
                    "receive_and_delete requires prefetch_count 1: buffered messages are already deleted on the "
                    "broker. Set Prefetch Count to 1."
                )
        if (
            source.settlement_mode is SettlementMode.PEEK
            and source.fetch_mode is FetchMode.INCREMENTAL_FETCH
            and (source.session_enabled or source.sub_queue is not SubQueue.NONE)
        ):
            raise ValueError(
                "peek with incremental_fetch is not supported on session entities or sub-queues; use full_fetch."
            )
        return self

    @model_validator(mode="after")
    def _validate_table_name(self) -> Self:
        table_name = self.destination.table_name
        if table_name and not _TABLE_NAME_RE.match(table_name):
            raise ValueError(
                "`destination.table_name` may contain only letters, digits, '-' and '_' "
                "and must not start or end with '-' or '_'."
            )
        return self
