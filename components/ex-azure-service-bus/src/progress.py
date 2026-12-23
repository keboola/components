"""Progress ticker and the SIGTERM terminate signal (CFTL-1157).

A run can take tens of minutes; between the start lines and the summary nothing else is logged. The
``ProgressTicker`` is a daemon thread that logs one INFO line every ``PROGRESS_INTERVAL_SECONDS`` with
the phase and the run's counters, and, when the terminate flag is set, one WARNING with what the
run already removed from the entity. It only reads the ``RunStats`` counters and logs: it never calls
the SDK (design spec §3.3, every SDK call stays on the main thread).

``install_sigterm`` makes SIGTERM only set that flag; the loops stop at their next check and
``BatchProcessor`` makes no further settle call. Installed by ``Component.run()`` only, never for a
sync action.
"""

import logging
import signal
import threading
import time
from collections.abc import Callable
from types import FrameType

from client import throttled_requests
from stats import RunStats, TerminateFlag

logger = logging.getLogger(__name__)

PROGRESS_INTERVAL_SECONDS = 60.0
# The ticker sleeps in slices this long so it notices the terminate flag and ``stop()`` quickly.
_POLL_SECONDS = 0.2


class ProgressTicker:
    """Daemon thread logging ``Progress: ...`` lines and the one terminate WARNING.

    ``interval`` and ``monotonic`` are injectable for tests; ``throttled`` reads the SDK's throttle
    counter (a plain int, no SDK call).
    """

    def __init__(
        self,
        stats: RunStats,
        *,
        interval: float = PROGRESS_INTERVAL_SECONDS,
        monotonic: Callable[[], float] | None = None,
        throttled: Callable[[], int] = throttled_requests,
        poll: float = _POLL_SECONDS,
    ) -> None:
        self._stats = stats
        self._interval = interval
        self._monotonic = monotonic or time.monotonic
        self._throttled = throttled
        self._poll = poll
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="progress-ticker", daemon=True)
        self._start = self._last_time = self._monotonic()
        self._last_received = 0
        self._terminate_logged = False
        self._lock = threading.Lock()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread; a terminate the thread has not yet reported is reported here, so a run that
        ends right after the signal never loses the line."""
        self._stopping.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)
        self._log_terminate_once()

    def _log_terminate_once(self) -> None:
        with self._lock:
            if self._terminate_logged or not self._stats.terminate.is_set():
                return
            self._terminate_logged = True
        logger.warning("%s", self.terminate_line())

    def _loop(self) -> None:
        while not self._stopping.wait(self._poll):
            try:
                self.tick()
            except Exception:
                logger.debug("Progress ticker failed", exc_info=True)

    def tick(self) -> None:
        """One check: the terminate WARNING (once) or, when the interval passed, a progress line."""
        if self._stats.terminate.is_set():
            self._log_terminate_once()
            return
        now = self._monotonic()
        if now - self._last_time >= self._interval:
            self.log_progress(now)

    def log_progress(self, now: float) -> None:
        stats = self._stats
        received = stats.received
        window = max(now - self._last_time, 1e-9)
        elapsed = max(now - self._start, 1e-9)
        recent_rate = (received - self._last_received) / window
        self._last_time, self._last_received = now, received
        logger.info(
            "Progress: %s: %s, %.1f msg/s (last %g s), %.1f msg/s overall, throttled %d, "
            "empty-receive retries %d, elapsed %d s.",
            stats.phase,
            self._counts(),
            recent_rate,
            self._interval,
            received / elapsed,
            self._throttled(),
            stats.empty_receive_retries,
            elapsed,
        )

    def _counts(self) -> str:
        stats = self._stats
        parts = [f"received {stats.received} message(s)", f"written {stats.written}"]
        for name, value in (
            ("completed", stats.completed),
            ("deferred", stats.deferred),
            ("deleted on receive", stats.deleted_on_receive),
            ("committed", stats.committed),
            ("already gone", stats.already_gone),
            ("orphans recovered", stats.orphans_recovered),
        ):
            if value:
                parts.append(f"{name} {value}")
        return ", ".join(parts)

    def terminate_line(self) -> str:
        """Counts only: what this run already removed from the entity, and that no table is imported."""
        stats = self._stats
        elapsed = int(self._monotonic() - self._start)
        if stats.mode == "complete":
            removed = f"{stats.completed} message(s) were already completed (deleted from the entity)"
        elif stats.mode == "receive_and_delete":
            removed = f"{stats.deleted_on_receive} message(s) were already deleted from the entity on receive"
        elif stats.mode == "defer_commit":
            removed = f"this run deferred {stats.deferred} message(s); they stay in the entity" + (
                f", and {stats.committed} message(s) of the previous run were deleted" if stats.committed else ""
            )
        else:
            removed = "no message was removed from the entity"
        return (
            f"Terminate signal received during {stats.phase} after {elapsed} s: {self._counts()}. "
            f"No further message is settled. Already removed: {removed}. "
            "A terminated job imports no tables, so the rows written so far are not loaded to Storage."
        )


def install_sigterm(event: TerminateFlag) -> Callable[[], None]:
    """Make SIGTERM set ``event`` (a lock-free flag) and nothing else; returns a function that restores the previous
    handler. Outside the main thread (no signal support) it installs nothing."""

    def handler(signum: int, frame: FrameType | None) -> None:
        event.set()

    try:
        previous = signal.signal(signal.SIGTERM, handler)
    except ValueError:  # not the main thread
        return lambda: None

    def restore() -> None:
        signal.signal(signal.SIGTERM, previous if previous is not None else signal.SIG_DFL)

    return restore
