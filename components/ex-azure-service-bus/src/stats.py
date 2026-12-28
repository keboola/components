"""Run statistics, warning aggregation and the effective-settings/summary log lines (Task 10, spec §6.12).

Every receive-loop, commit and settlement module funnels its outcome counts through one ``RunStats``
instance so ``component.py`` logs exactly one run summary at the end of a run, whatever mode ran.
``warn`` deduplicates by key so a condition re-checked every batch (e.g. the legacy-queue
``write_always`` gap, an approximate watermark, a prefetch > 1 note) is logged once per run, not once
per batch, while still being counted for the "N warning(s) raised" line. ``log_effective_settings`` is
the companion line logged once at run start: every behaviour-affecting setting, never an auth field,
with a `` (default)`` suffix on anything left at its model default.
"""

import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import InitVar, dataclass, field
from typing import Any

from configuration import (
    AdvancedConfig,
    BodyConfig,
    Configuration,
    DestinationConfig,
    LimitsConfig,
    SettlementMode,
    SourceConfig,
)
from entity import EntityInfo, EntityRef

logger = logging.getLogger(__name__)

_RETRY_DISPOSITION = "retry"


def _mark(value: Any, default: Any) -> str:
    """``<value>`` or ``<value> (default)`` when it equals the field's model default (§6.12)."""
    return f"{value} (default)" if value == default else f"{value}"


def _mark_table_name(table_name: str, default_table_name: str) -> str:
    """Like ``_mark``, but comparing the raw (possibly empty) model values first -- an explicit
    ``table_name`` that happens to be the literal string ``"derived"`` must never be marked
    ``(default)`` just because the empty default also displays as ``"derived"``."""
    display = table_name or "derived"
    return f"{display} (default)" if table_name == default_table_name else display


class TerminateFlag:
    """The run's terminate signal: a plain flag, so the SIGTERM handler (which runs on the main thread,
    possibly inside a wait) takes no lock -- a ``threading.Event`` would deadlock when the signal lands
    while the same thread holds the Event's lock. ``wait`` polls it in short slices."""

    POLL_SECONDS = 0.1

    def __init__(self) -> None:
        self._flag = False

    def set(self) -> None:
        self._flag = True

    def is_set(self) -> bool:
        return self._flag

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds, returning as soon as the flag is set (within one slice)."""
        end = time.monotonic() + timeout
        while not self._flag:
            left = end - time.monotonic()
            if left <= 0:
                break
            time.sleep(min(self.POLL_SECONDS, left))
        return self._flag


@dataclass
class RunStats:
    """Per-run counters plus the two spec §6.12 log lines.

    ``monotonic`` is the R-4 injectable clock (``None`` resolves to ``time.monotonic`` at
    construction) used to report ``duration_s`` in ``summary_line()``; it is an ``InitVar``, not a
    public field, since it is consumed once in ``__post_init__`` and never read back.
    """

    mode: str
    received: int = 0
    written: int = 0
    completed: int = 0
    deferred: int = 0
    deleted_on_receive: int = 0
    committed: int = 0
    already_gone: int = 0
    carried_forward: int = 0
    dropped_stale: int = 0
    orphans_recovered: int = 0
    orphans_left: int = 0
    settlement_failures: int = 0
    recoveries: int = 0
    empty_receive_retries: int = 0
    throttled: int = 0
    unreadable_recycles: int = 0
    expired_skipped: int = 0
    skipped_scheduled: int = 0
    max_delivery_count: int = 0
    amqp_timestamps_out_of_range: int = 0
    orphans_guarded: list[int] = field(default_factory=list)
    unreadable: Counter[str] = field(default_factory=Counter)
    stop_reason: str = ""
    warnings: dict[str, str] = field(default_factory=dict)
    # What the run is doing (set by ``Component.run()``; the progress ticker logs it) and the terminate
    # signal: SIGTERM only sets the flag, the loops and the batch processor poll it.
    phase: str = "starting"
    terminate: TerminateFlag = field(default_factory=TerminateFlag)
    # Max Duration counts from the creation of this object (the first statement of the run). ``None``: no deadline.
    max_duration_seconds: float | None = None
    monotonic: InitVar[Callable[[], float] | None] = None

    def __post_init__(self, monotonic: Callable[[], float] | None) -> None:
        self._monotonic = monotonic or time.monotonic
        self._start = self._monotonic()

    def now(self) -> float:
        """The run's monotonic clock; every deadline and ``duration_s`` read it."""
        return self._monotonic()

    def seconds_left(self) -> float:
        """Seconds until Max Duration (counted from the start of the run), never below 0; infinite when no
        deadline is set."""
        if self.max_duration_seconds is None:
            return float("inf")
        return max(0.0, self.max_duration_seconds - (self._monotonic() - self._start))

    def deadline_reached(self) -> bool:
        return self.seconds_left() <= 0

    def should_stop(self) -> bool:
        """The one "stop now?" check of the commit and the orphan scan: terminated or out of time."""
        return self.terminate.is_set() or self.deadline_reached()

    def pause(self, seconds: float) -> None:
        """Wait ``seconds``, but wake at once when the run is terminated (instead of ``time.sleep``)."""
        self.terminate.wait(seconds)

    def warn(self, key: str, message: str) -> None:
        """Log ``message`` at WARNING and store it under ``key`` -- but only the first time ``key``
        is raised this run; a later call with the same key (even a different message) is silent."""
        if key in self.warnings:
            return
        self.warnings[key] = message
        logger.warning("%s", message)

    def note_throttled(self, count: int) -> None:
        """Record the throttled requests the SDK reported this run (``client.throttled_requests``) and
        make a busy namespace visible (§6.5): SDK-reported ServerBusy errors and the receive loop's
        reconnects after empty receives -- a throttled Standard-tier namespace mostly shows as the
        latter [live, Phase 8: Azure counted 43 throttled requests during a 928k-message run whose SDK
        reported none, while 22 receives came back empty] -- are one WARNING with the tier hint."""
        self.throttled = count
        signs = []
        if count:
            signs.append(f"throttled {count} request(s) (ServerBusy; the SDK retried them)")
        if self.empty_receive_retries:
            signs.append(
                f"returned no messages to {self.empty_receive_retries} receive(s) although messages were "
                "available (the run reconnected and continued)"
            )
        if signs:
            self.warn(
                "throttled",
                f"Service Bus {' and '.join(signs)} -- typical of a namespace at its throughput limit (Standard "
                "tier: about 1,000 operations per second, shared by every client of the namespace) or of a stalled "
                "receive link. Nothing was lost. If runs slow down or stop before the entity is drained, lower Batch "
                "Size / Prefetch Count, run fewer consumers at once, or use the Premium tier.",
            )

    def note_delivery_count(self, n: int) -> None:
        """Feed the J8 delivery-count high-water mark from every message read this run."""
        self.max_delivery_count = max(self.max_delivery_count, n)

    def note_amqp_timestamp_out_of_range(self) -> None:
        """Count one AMQP ``creation-time`` / ``absolute-expiry-time`` left empty because it could
        not be converted (P4-18); ``log_summary`` reports the total as one WARNING."""
        self.amqp_timestamps_out_of_range += 1

    def unreadable_total(self) -> int:
        """Unreadable bodies actually disposed of this run: every ``unreadable`` count whose
        disposition (the part after the last ``:``) is not ``retry`` -- a retry is a recycle
        attempt, not a final disposition, and is already counted separately in ``unreadable_recycles``."""
        return sum(count for key, count in self.unreadable.items() if key.rsplit(":", 1)[-1] != _RETRY_DISPOSITION)

    def summary_line(self) -> str:
        """One line of ``name=value`` pairs (§6.12); zero counters are omitted except
        ``received`` / ``written`` / ``stop``, which are always shown."""
        duration_s = round(self._monotonic() - self._start, 3)
        tokens = [f"mode={self.mode}", f"received={self.received}", f"written={self.written}"]
        optional_counts = (
            ("completed", self.completed),
            ("deferred", self.deferred),
            ("deleted_on_receive", self.deleted_on_receive),
            ("committed", self.committed),
            ("already_gone", self.already_gone),
            ("carried_forward", self.carried_forward),
            ("dropped_stale", self.dropped_stale),
            ("orphans_recovered", self.orphans_recovered),
            ("orphans_left", self.orphans_left),
            ("orphans_guarded", len(self.orphans_guarded)),
            ("settlement_failures", self.settlement_failures),
            ("recoveries", self.recoveries),
            ("empty_receive_retries", self.empty_receive_retries),
            ("throttled", self.throttled),
            ("unreadable_recycles", self.unreadable_recycles),
            ("expired_skipped", self.expired_skipped),
            ("skipped_scheduled", self.skipped_scheduled),
            ("max_delivery_count", self.max_delivery_count),
            ("amqp_timestamps_out_of_range", self.amqp_timestamps_out_of_range),
        )
        tokens.extend(f"{name}={value}" for name, value in optional_counts if value)
        tokens.extend(
            f"unreadable_{key.replace(':', '_')}={count}" for key, count in sorted(self.unreadable.items()) if count
        )
        tokens.append(f"stop={self.stop_reason}")
        tokens.append(f"msg_per_s={self.received / duration_s if duration_s > 0 else 0:.1f}")
        tokens.append(f"duration_s={duration_s}")
        return " ".join(tokens)

    def log_summary(self) -> None:
        """One INFO line with ``summary_line()``, plus a second INFO line with the number of
        distinct warnings raised this run when at least one was. AMQP timestamps left empty are
        reported here, once, with the run's total (P4-18)."""
        if self.amqp_timestamps_out_of_range:
            self.warn(
                "amqp_timestamps_out_of_range",
                f"{self.amqp_timestamps_out_of_range} AMQP timestamp value(s) (creation-time / absolute-expiry-time) "
                "were out of range and left empty; their messages were written and settled normally.",
            )
        logger.info(self.summary_line())
        if self.warnings:
            logger.info("%d warning(s) were raised during this run.", len(self.warnings))


def log_effective_settings(config: Configuration, entity: EntityRef) -> None:
    """One INFO line at run start naming every behaviour-affecting setting (§6.12) -- source,
    limits, body, destination and advanced values -- never an auth field. A value equal to its
    model's default is suffixed `` (default)``."""
    source = config.source
    default_source = SourceConfig(entity_type=source.entity_type)
    limits, default_limits = config.limits, LimitsConfig()
    body, default_body = config.body, BodyConfig()
    destination, default_destination = config.destination, DestinationConfig()
    advanced, default_advanced = config.advanced, AdvancedConfig()

    tokens = [
        f"settlement_mode={_mark(source.settlement_mode, default_source.settlement_mode)}",
        f"entity={entity.path}",
        f"sub_queue={_mark(entity.sub_queue, default_source.sub_queue)}",
        f"sessions={_mark(source.session_enabled, default_source.session_enabled)}",
    ]
    if source.settlement_mode is SettlementMode.PEEK:
        tokens.append(f"fetch_mode={_mark(source.fetch_mode, default_source.fetch_mode)}")
    else:  # peek ignores the idle timeout (§5.3)
        tokens.append(f"idle_timeout_seconds={_mark(source.idle_timeout_seconds, default_source.idle_timeout_seconds)}")
    tokens.extend(
        [
            f"max_messages={_mark(limits.max_messages, default_limits.max_messages)}",
            f"stop_at_job_start={_mark(limits.stop_at_job_start, default_limits.stop_at_job_start)}",
            f"body_format={_mark(body.body_format, default_body.body_format)}",
            f"unreadable_body={_mark(body.unreadable_body, default_body.unreadable_body)}",
            f"load_type={_mark(destination.load_type, default_destination.load_type)}",
            f"primary_key={_mark(destination.primary_key, default_destination.primary_key)}",
            "table_name=" + _mark_table_name(destination.table_name, default_destination.table_name),
            f"max_duration_seconds={_mark(advanced.max_duration_seconds, default_advanced.max_duration_seconds)}",
            f"batch_size={_mark(advanced.batch_size, default_advanced.batch_size)}",
            f"prefetch_count={_mark(advanced.prefetch_count, config.default_prefetch())}",
            f"recovery_wait_seconds={_mark(advanced.recovery_wait_seconds, default_advanced.recovery_wait_seconds)}",
        ]
    )
    logger.info(" ".join(tokens))


def warn_delivery_count(stats: RunStats, info: EntityInfo, entity: EntityRef) -> None:
    """defer_commit preconditions: a max delivery count of 1 or 2 defeats the recovery of a failed run's
    deferrals. Only a value read from the entity's metadata warns (not for a sub-queue); the fallback default (10) is a guess."""
    if not info.max_delivery_count_known or entity.is_sub_queue:
        return  # a sub-queue's metadata is its parent's: the max delivery count moves nothing out of a DLQ
    if info.max_delivery_count <= 1:
        stats.warn(
            "max_delivery_count_1",
            f"The max delivery count of '{entity.path}' is {info.max_delivery_count}: every deferred message is "
            "moved to the dead-letter queue by Service Bus (a deferred receive counts as a delivery). Its row is "
            "still written, but defer_commit cannot keep messages DEFERRED on this entity; raise the max delivery "
            "count to at least 3.",
        )
    elif info.max_delivery_count == 2:
        stats.warn(
            "max_delivery_count_2",
            f"The max delivery count of '{entity.path}' is 2: orphans of a failed run can never be recovered "
            "(a fresh orphan is already guarded against one more delivery), they stay DEFERRED. Raise the max "
            "delivery count to at least 3.",
        )
