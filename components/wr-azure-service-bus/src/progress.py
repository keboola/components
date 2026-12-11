"""Run progress for the writer: SDK log quieting and counting, and a progress ticker.

The Azure SDK reports every retry and every throttled request as an INFO line. Those lines are hidden
(unless the platform debug mode is on) and only counted, so the job log carries counts instead of noise.
The ticker thread logs one progress line per interval and never calls the SDK: it only reads counters.
"""

import logging
import threading
import time
from collections.abc import Callable
from typing import Protocol

logger = logging.getLogger(__name__)

PROGRESS_INTERVAL_SECONDS = 60
POLL_SECONDS = 1.0

# SDK 7.14.3: the retry line is "%r has an exception (%r). Retrying..." (_base_handler._backoff, INFO, once per
# retry). A throttled request is reported by the pyamqp transport as "AMQP error occurred: (...), condition:
# (b'com.microsoft:server-busy') ..." (INFO).
_RETRY_TEXT = "Retrying..."
_THROTTLE_LINE = "AMQP error occurred"
_THROTTLE_CONDITION = "com.microsoft:server-busy"

THROTTLE_WARNING = (
    "Service Bus throttled {count} request(s) (ServerBusy; the SDK retried them) -- typical of a namespace at "
    "its throughput limit (Standard tier: about 1,000 operations per second, shared by every client of the "
    "namespace). Nothing was lost. If runs are slow, set Max Messages per Second a little below the msg/s of the Progress lines, run fewer "
    "clients against the namespace at once or use the Premium tier."
)


class SdkCounter(logging.Handler):
    """Counts the SDK's retry and throttling reports and prints nothing."""

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.retries = 0
        self.throttled = 0

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if _RETRY_TEXT in message:
            self.retries += 1
        if _THROTTLE_LINE in message and _THROTTLE_CONDITION in message:
            self.throttled += 1


SDK_COUNTER = SdkCounter()


def is_debug() -> bool:
    """True in the platform debug mode (the root logger then emits DEBUG)."""
    return logging.getLogger().isEnabledFor(logging.DEBUG)


def configure_logging(debug: bool) -> None:
    """Hide the SDK's INFO lines unless ``debug`` and count retries and throttling.

    Idempotent: the counter is reset and installed once. ``azure.servicebus`` always feeds the counter and
    reaches the job log only in debug mode.
    """
    # Kept at CRITICAL outside debug on purpose: the SDK logs its own tracebacks for errors handled here, the executor
    # marks every stderr line as an error, and SDK lines are not redacted; real failures reach the log via exceptions.
    logging.getLogger("azure").setLevel(logging.INFO if debug else logging.CRITICAL)
    servicebus = logging.getLogger("azure.servicebus")
    servicebus.setLevel(logging.INFO)
    servicebus.propagate = debug
    for existing in [h for h in servicebus.handlers if isinstance(h, SdkCounter)]:
        servicebus.removeHandler(existing)
    SDK_COUNTER.retries = 0
    SDK_COUNTER.throttled = 0
    servicebus.addHandler(SDK_COUNTER)


def log_throttle_warning(throttled: int) -> None:
    """One WARNING with the Standard-tier hint when the SDK reported throttled requests."""
    if throttled > 0:
        logger.warning(THROTTLE_WARNING.format(count=throttled))


class SendStats(Protocol):
    """What the ticker and the end lines read from the sender."""

    sent_count: int
    batches: int
    first_send_at: float | None
    last_sent_at: float | None


def rate(count: int, seconds: float) -> int:
    """Whole messages per second; 0 when no time has passed."""
    return int(count / seconds) if seconds > 0 else 0


def format_summary(stats: SendStats) -> str:
    """The stats part of an end line: batches, send duration, msg/s, SDK retries, throttled."""
    if stats.first_send_at is not None and stats.last_sent_at is not None:
        duration = stats.last_sent_at - stats.first_send_at
    else:
        duration = 0.0
    return (
        f"{stats.batches} batch(es), {duration:.0f} s sending, {rate(stats.sent_count, duration)} msg/s, "
        f"SDK retries {SDK_COUNTER.retries}, throttled {SDK_COUNTER.throttled}"
    )


class Ticker:
    """Daemon thread: one INFO progress line per interval, and one line right after a terminate request.

    It only reads counters; it never calls the SDK. ``clock`` and ``interval`` are injectable; ``tick()`` does one
    step so tests can drive it without a thread.
    """

    def __init__(
        self,
        stats: SendStats,
        stop: threading.Event,
        interval: float = PROGRESS_INTERVAL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        poll: float = POLL_SECONDS,
    ) -> None:
        self._stats = stats
        self._stop = stop
        self._interval = interval
        self._clock = clock
        self._poll = poll
        self._done = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="progress-ticker", daemon=True)
        self._started_at = clock()
        self._last_at = self._started_at
        self._last_sent = 0
        self._terminate_logged = False

    def start(self) -> None:
        self._started_at = self._last_at = self._clock()
        self._thread.start()

    def close(self) -> None:
        """Stop the thread and wait for it."""
        self._done.set()
        if self._thread.is_alive():
            self._thread.join()
        self._log_terminate()

    def _log_terminate(self) -> None:
        if self._stop.is_set() and not self._terminate_logged:
            self._terminate_logged = True
            logger.info(
                "terminate received, %d confirmed so far, stopping after the send in flight",
                self._stats.sent_count,
            )

    def _loop(self) -> None:
        while not self._done.wait(self._poll):
            self.tick()

    def tick(self) -> None:
        now = self._clock()
        self._log_terminate()
        if now - self._last_at < self._interval:
            return
        sent = self._stats.sent_count
        window = now - self._last_at
        first = self._stats.first_send_at
        overall = rate(sent, now - first) if first is not None else 0
        logger.info(
            "Progress: sent %d message(s) in %d batch(es), %d msg/s (last %d s), %d msg/s overall, "
            "SDK retries %d, throttled %d, elapsed %d s.",
            sent,
            self._stats.batches,
            rate(sent - self._last_sent, window),
            round(window),
            overall,
            SDK_COUNTER.retries,
            SDK_COUNTER.throttled,
            now - self._started_at,
        )
        self._last_at = now
        self._last_sent = sent
