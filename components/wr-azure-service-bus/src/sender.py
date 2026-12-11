"""Batching send orchestration around a single ServiceBusSender.

Fills a message batch until it is full -- by the SDK's size limit
(``MessageSizeExceededError``) or the configured ``batch_size`` count, whichever
comes first -- then flushes and re-adds the overflowing message. A message that
overflows an empty batch is sent unbatched; one that overflows even then exceeds
the entity's single-message cap and fails the row (:class:`UserException`).

The sender is injected (``ServiceBusSender``), so the Azure SDK boundary is
mockable in tests with a duck-typed fake -- Service Bus is AMQP, not HTTP, so
the send path cannot be recorded with vcrpy.
"""

import logging
import math
import threading
import time
from collections.abc import Callable, Iterable

from azure.servicebus import ServiceBusMessage, ServiceBusMessageBatch, ServiceBusSender
from azure.servicebus.exceptions import MessageSizeExceededError, ServiceBusError
from keboola.component.exceptions import UserException

from client import redact_secrets, to_user_exception

logger = logging.getLogger(__name__)

# SDK retry budget for a run (not for testConnection, which keeps the SDK defaults and must stay under the 30 s
# sync-action limit). Exponential back-off waits 2, 4, 8, 16, 30, 30 s = 90 s: the first wait matches Azure's
# "wait 2 seconds" for ServerBusy, the later ones let a saturated namespace recover. Fixed values, not config fields.
SEND_RETRY_TOTAL = 6
SEND_RETRY_BACKOFF_FACTOR = 1.0
SEND_RETRY_BACKOFF_MAX = 30
SEND_RETRY = {
    "retry_total": SEND_RETRY_TOTAL,
    "retry_backoff_factor": SEND_RETRY_BACKOFF_FACTOR,
    "retry_backoff_max": SEND_RETRY_BACKOFF_MAX,
    "retry_mode": "exponential",
}
SEND_ATTEMPTS_SECONDS = 60  # time left for the attempts themselves on top of the back-off waits
# The SDK checks the send timeout across all retries and stops before a back-off that would cross it, so the
# timeout is computed from the retry settings. It also bounds a stalled AMQP link: the job fails with an
# actionable timeout error instead of hanging.
SEND_TIMEOUT_SECONDS = (
    math.ceil(
        sum(min(SEND_RETRY_BACKOFF_MAX, SEND_RETRY_BACKOFF_FACTOR * 2**n) for n in range(1, SEND_RETRY_TOTAL + 1))
    )
    + SEND_ATTEMPTS_SECONDS
)

# The SDK's ServiceBusMessageBatch.size_in_bytes (what add_message enforces) under-counts
# the true AMQP wire encoding of the batch envelope by a few dozen bytes, and
# create_message_batch() caps a batch at exactly the link's max message size
# (MAX_BATCH_SIZE_STANDARD / _PREMIUM) with no headroom. A batch packed right up to that cap
# therefore encodes slightly OVER the broker limit and is rejected on send. Reserve this
# margin below the link max so a full batch still fits on the wire. 1 KiB is ~16x the observed
# overshoot and a negligible fraction of the 256 KB / 1 MB caps.
BATCH_SIZE_SAFETY_MARGIN_BYTES = 1024


class StopFlag:
    """Terminate flag set from a signal handler.

    A plain bool, no lock: ``threading.Event.set()`` takes a non-reentrant lock, which would deadlock when the
    SIGTERM handler (main thread) interrupts a wait that holds it. Readers poll ``is_set()``.
    """

    def __init__(self) -> None:
        self._set = False

    def set(self) -> None:
        self._set = True

    def is_set(self) -> bool:
        return self._set


# The pacing wait sleeps in slices of at most this many seconds and re-checks the flag between them.
STOP_POLL_SECONDS = 0.2


class Terminated(Exception):
    """A terminate request (SIGTERM) stopped the run before the next send; ``sent_count`` messages were confirmed."""

    def __init__(self, sent_count: int) -> None:
        super().__init__(f"terminated after {sent_count} confirmed message(s)")
        self.sent_count = sent_count


class MessageSender:
    """Wrap one ServiceBusSender with size-and-count batching plus close-safety."""

    def __init__(
        self,
        sender: ServiceBusSender,
        batch_size: int,
        entity_name: str = "",
        stop: StopFlag | threading.Event | None = None,
        max_rate: int = 0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._sender = sender
        self._stop = stop or StopFlag()
        self._max_rate = max_rate  # messages per second; 0 = no pacing
        self._clock = clock
        self._sleep = sleep
        self._next_send_at = 0.0
        self._batch_size = min(batch_size, max_rate) if max_rate else batch_size
        self._entity_name = entity_name
        self._batch_max_size: int | None = None  # link max minus the safety margin; resolved on first batch
        self.sent_count = 0  # messages confirmed delivered so far (for partial-failure reporting)
        self.batches = 0  # confirmed sends (a single unbatched message counts as one)
        self.first_send_at: float | None = None  # monotonic time the first send started
        self.last_sent_at: float | None = None  # monotonic time the last send was confirmed

    def _new_batch(self) -> ServiceBusMessageBatch:
        """Create a batch capped a safety margin below the link's max message size.

        The first call probes the link-negotiated max via a throwaway batch (also the
        first real broker round-trip), so it is only reached once there is a message to
        send -- an empty input opens no link.
        """
        if self._batch_max_size is None:
            link_max = self._sender.create_message_batch().max_size_in_bytes
            self._batch_max_size = max(link_max - BATCH_SIZE_SAFETY_MARGIN_BYTES, BATCH_SIZE_SAFETY_MARGIN_BYTES)
        return self._sender.create_message_batch(max_size_in_bytes=self._batch_max_size)

    def send(self, messages: Iterable[ServiceBusMessage]) -> int:
        """Send every message, batching by size and count; return the number sent."""
        try:
            return self._send_all(messages)
        except ServiceBusError as e:
            # Auth failure / missing entity / connection loss on a flush -> user-fixable (G3).
            raise to_user_exception(e, self._entity_name) from e

    def _send_all(self, messages: Iterable[ServiceBusMessage]) -> int:
        # Created lazily on the first message. create_message_batch() is the first
        # real broker round-trip -- it opens the AMQP link to read the entity's max
        # message size -- so an empty input table must send nothing without it.
        batch: ServiceBusMessageBatch | None = None
        batch_count = 0

        for message in messages:
            self._check_stop()
            if batch is None:
                batch = self._new_batch()
            if batch_count >= self._batch_size:
                self._flush(batch, batch_count)
                batch = self._new_batch()
                batch_count = 0

            if self._try_add(batch, message):
                batch_count += 1
            elif batch_count > 0:
                # The current (non-empty) batch is full: flush and start fresh.
                self._flush(batch, batch_count)
                batch = self._new_batch()
                batch_count = 0
                if self._try_add(batch, message):
                    batch_count += 1
                else:
                    self._send_single(message)
            else:
                # Overflows an empty batch: too big to batch, send it on its own.
                self._send_single(message)

        if batch is not None and batch_count > 0:
            self._flush(batch, batch_count)

        return self.sent_count

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise Terminated(self.sent_count)

    def _send(self, payload: ServiceBusMessageBatch | ServiceBusMessage, count: int) -> None:
        """The one place that sends: stop check, timeout, and the confirmed-send counters."""
        self._check_stop()
        self._wait_for_rate()
        self._check_stop()
        started = self._clock()
        if self.first_send_at is None:
            self.first_send_at = started
        try:
            self._sender.send_messages(payload, timeout=SEND_TIMEOUT_SECONDS)
        except MessageSizeExceededError as e:
            if isinstance(payload, ServiceBusMessage):
                raise UserException(
                    "A message exceeds the target entity's single-message size limit and cannot be sent. "
                    "Reduce the row size, or target a Premium-tier entity with a higher cap."
                ) from e
            raise
        self.sent_count += count
        self.batches += 1
        self.last_sent_at = self._clock()
        if self._max_rate:
            self._next_send_at = started + count / self._max_rate

    def _wait_for_rate(self) -> None:
        """Pace sends evenly; sleeps in short slices so a terminate request ends the wait within one slice."""
        if not self._max_rate:
            return
        while not self._stop.is_set():
            remaining = self._next_send_at - self._clock()
            if remaining <= 0:
                return
            self._sleep(min(remaining, STOP_POLL_SECONDS))

    def _flush(self, batch: ServiceBusMessageBatch, batch_count: int) -> None:
        self._send(batch, batch_count)

    @staticmethod
    def _try_add(batch: ServiceBusMessageBatch, message: ServiceBusMessage) -> bool:
        try:
            batch.add_message(message)
            return True
        except MessageSizeExceededError:
            return False

    def _send_single(self, message: ServiceBusMessage) -> None:
        self._send(message, 1)

    def close(self) -> None:
        """Close the sender, swallowing a post-delivery close error as a warning (G4)."""
        try:
            self._sender.close()
        except Exception as e:  # noqa: BLE001 - G4: messages are already delivered; surfacing a
            # post-delivery close error would trigger a Keboola re-run and resend, so swallow it.
            logger.warning("Ignoring Service Bus sender close error after delivery: %s", redact_secrets(str(e)))
