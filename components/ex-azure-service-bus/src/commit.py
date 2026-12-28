"""Deferred-message commit (H5), orphan scan (H3) and foreign-deferral probe (Tasks 12-13, spec §6.3, §6.4).

``PendingCommitter`` deletes the messages the previous defer-commit run deferred -- this row's
stored pending set -- at the start of every destructive mode, before anything is received. Each
stored (entity, session, partition) group is read back by sequence number on a RECEIVE_AND_DELETE
receiver of the dedicated commit client (``retry_total=0``), in chunks of at most 250 sequence
numbers and 16 MiB of bodies, generated lazily from the stored ranges (a range can cover millions
of sequence numbers); the returned messages are discarded (the run that deferred them
already imported their rows). The commit client has no SDK retries, so the transient errors are
retried here (2 / 4 / 8 s); a sequence number the broker no longer has is bisected out and counted
as already gone. Failing here is safe: nothing has been received yet and the input state is
untouched, so the next run simply retries.

``OrphanScanner`` (C2 only, after H5) peeks the entity for ``DEFERRED`` messages no state owns --
the deferrals of a C2 run whose state was lost -- and recovers them through the batch processor,
which writes their rows and re-defers them into the new pending set. ``ForeignDeferralProbe``
(C1 / C3) only reports such messages. Message bodies are never logged.
"""

import logging
from collections import defaultdict
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from functools import partial
from itertools import batched
from typing import Any, NamedTuple

from azure.servicebus import ServiceBusClient, ServiceBusMessageState, ServiceBusReceiveMode
from azure.servicebus.exceptions import (
    MessageNotFoundError,
    MessagingEntityNotFoundError,
    OperationTimeoutError,
    ServiceBusAuthenticationError,
    ServiceBusAuthorizationError,
    ServiceBusCommunicationError,
    ServiceBusConnectionError,
    ServiceBusError,
    ServiceBusServerBusyError,
    SessionCannotBeLockedError,
)
from keboola.component.exceptions import UserException

from client import ServiceBusConnector, redact_secrets, to_user_exception
from entity import EntityInfo, EntityRef, partition_of
from settlement import BatchProcessor
from state import STATE_BUDGET_BYTES, PendingEntity, PendingGroup
from stats import RunStats

logger = logging.getLogger(__name__)

COMMIT_MAX_COUNT = 250  # sequence numbers per deferred-receive call (broker limit [live])
COMMIT_MAX_BYTES = 16 * 1024 * 1024  # bodies per deferred-receive call
TRANSIENT_BACKOFF_SECONDS = (2, 4, 8)
TRANSIENT_ERRORS = (
    ServiceBusServerBusyError,
    ServiceBusConnectionError,
    ServiceBusCommunicationError,
    OperationTimeoutError,
)
DEFERRED_RECEIVE_TIMEOUT_SECONDS = 60
ORPHAN_PAGE_SIZE = 250
ORPHAN_PAGE_CAP = 20  # consecutive peek pages without a recoverable orphan after which the scan stops
PEEK_CHECK_PAGES = 8  # peek pages the existence check of a chunk reads at most before it falls back to bisection
COUNT_BUDGET_SECONDS = 15  # the count-only continuation after Max Duration stops after this long
ORPHAN_GUARD_LISTED = 20  # guarded sequence numbers named in the WARNING

_SESSION_LOCKED: tuple[type[Exception], ...] = (SessionCannotBeLockedError,)
# The stored entity is gone or no longer readable with these credentials (a missing queue via SAS
# reads as an authentication failure [live]).
_STALE_ERRORS = (MessagingEntityNotFoundError, ServiceBusAuthenticationError, ServiceBusAuthorizationError)


def commit_chunk_size(max_body_bytes: int) -> int:
    """Sequence numbers per deferred-receive call for a group whose largest body is
    ``max_body_bytes``: at most 250 and at most 16 MiB of bodies, but always at least one (a body
    above 16 MiB goes alone)."""
    return max(1, min(COMMIT_MAX_COUNT, COMMIT_MAX_BYTES // max(1, max_body_bytes)))


class RunStopped(Exception):
    """The run was terminated while a retry waited: no further Service Bus call is made."""


def with_transient_retry[T](
    fn: Callable[[], T],
    *,
    sleep: Callable[[float], None],
    extra: tuple[type[Exception], ...] = (),
    terminated: Callable[[], bool] | None = None,
) -> T:
    """Call ``fn``; on one of ``TRANSIENT_ERRORS`` (or ``extra``) sleep 2 / 4 / 8 s and call it again
    -- at most four calls -- then let the last error propagate. ``sleep`` wakes early on terminate;
    when ``terminated`` then says so, ``RunStopped`` is raised instead of calling ``fn`` again."""
    retryable = TRANSIENT_ERRORS + extra
    for delay in TRANSIENT_BACKOFF_SECONDS:
        try:
            return fn()
        except retryable as error:
            logger.info("Service Bus reported %s; retrying in %s s.", type(error).__name__, delay)
            sleep(delay)
            if terminated is not None and terminated():
                raise RunStopped from error
    return fn()


class DeferredReceive(NamedTuple):
    """The outcome of one deferred receive: the messages returned and the sequence numbers the
    broker no longer has."""

    received: list[Any]
    not_found: list[int]


def receive_deferred_bisect(
    receiver: Any,
    seqs: list[int],
    *,
    sleep: Callable[[float], None],
    extra: tuple[type[Exception], ...] = (),
    terminated: Callable[[], bool] | None = None,
) -> DeferredReceive:
    """One deferred receive of ``seqs`` (one partition, at most 250). A ``MessageNotFoundError``
    fails the whole call [live], so the call is split in halves until every missing sequence number
    fails alone; those are returned as not found. Every call goes through
    :func:`with_transient_retry` (``extra`` is passed on)."""
    if not seqs:
        return DeferredReceive([], [])
    call = partial(receiver.receive_deferred_messages, seqs, timeout=DEFERRED_RECEIVE_TIMEOUT_SECONDS)
    try:
        return DeferredReceive(list(with_transient_retry(call, sleep=sleep, extra=extra, terminated=terminated)), [])
    except MessageNotFoundError:
        if len(seqs) == 1:
            return DeferredReceive([], list(seqs))
    return _bisect_halves(receiver, seqs, sleep=sleep, extra=extra, terminated=terminated)


def _bisect_halves(
    receiver: Any,
    seqs: list[int],
    *,
    sleep: Callable[[float], None],
    extra: tuple[type[Exception], ...],
    terminated: Callable[[], bool] | None,
) -> DeferredReceive:
    """The split step of :func:`receive_deferred_bisect`, after the call for all of ``seqs`` failed."""
    if terminated is not None and terminated():
        raise RunStopped  # no further split request after a terminate
    middle = len(seqs) // 2
    left = receive_deferred_bisect(receiver, seqs[:middle], sleep=sleep, extra=extra, terminated=terminated)
    right = receive_deferred_bisect(receiver, seqs[middle:], sleep=sleep, extra=extra, terminated=terminated)
    return DeferredReceive(left.received + right.received, left.not_found + right.not_found)


def peek_present(
    receiver: Any,
    seqs: list[int],
    *,
    sleep: Callable[[float], None],
    terminated: Callable[[], bool] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> set[int] | None:
    """The sequence numbers of ``seqs`` (ascending) the entity still holds, found by peeking from the
    first one until past the last one or the end of the entity. ``None`` when the peek cannot say (a
    non-transient Service Bus error, or the chunk spans more than ``PEEK_CHECK_PAGES`` pages): the
    caller then bisects. Never receives or settles anything. Transient errors that outlast the retry
    propagate like the receive's own. ``should_stop`` (terminate or Max Duration) is checked before every
    page, the first included: ``_Stopped`` is raised."""
    wanted, present = set(seqs), set()
    start, last = seqs[0], seqs[-1]
    for _ in range(PEEK_CHECK_PAGES):
        if should_stop is not None and should_stop():
            raise _Stopped
        call = partial(
            receiver.peek_messages, ORPHAN_PAGE_SIZE, sequence_number=start, timeout=DEFERRED_RECEIVE_TIMEOUT_SECONDS
        )
        try:
            page = with_transient_retry(call, sleep=sleep, terminated=terminated)
        except TRANSIENT_ERRORS:
            raise
        except ServiceBusError:
            return None
        if not page:
            return present
        present.update(message.sequence_number for message in page if message.sequence_number in wanted)
        end = page[-1].sequence_number
        if end >= last:
            return present
        start = end + 1
    return None


def receive_deferred_checked(
    receiver: Any,
    seqs: list[int],
    *,
    sleep: Callable[[float], None],
    extra: tuple[type[Exception], ...] = (),
    terminated: Callable[[], bool] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> DeferredReceive:
    """Like :func:`receive_deferred_bisect` for a chunk on a plain entity (ascending ``seqs``), but a
    ``MessageNotFoundError`` is answered by one peek instead of a bisection: the numbers the peek does
    not return are already gone, only the rest is requested again. That request is bisected when it
    still fails (a message can expire or settle between the peek and the request), and so is the whole
    chunk when the peek cannot say. Only numbers of ``seqs`` are ever requested."""
    if not seqs:
        return DeferredReceive([], [])
    call = partial(receiver.receive_deferred_messages, seqs, timeout=DEFERRED_RECEIVE_TIMEOUT_SECONDS)
    try:
        return DeferredReceive(list(with_transient_retry(call, sleep=sleep, extra=extra, terminated=terminated)), [])
    except MessageNotFoundError:
        if len(seqs) == 1:
            return DeferredReceive([], list(seqs))
    if terminated is not None and terminated():
        raise RunStopped
    present = peek_present(receiver, seqs, sleep=sleep, terminated=terminated, should_stop=should_stop)
    if should_stop is not None and should_stop():
        raise _Stopped  # no destructive request after terminate / Max Duration: the chunk stays pending
    if present is None:
        return _bisect_halves(receiver, seqs, sleep=sleep, extra=(), terminated=terminated)
    gone = [seq for seq in seqs if seq not in present]
    result = receive_deferred_bisect(
        receiver, [seq for seq in seqs if seq in present], sleep=sleep, terminated=terminated
    )
    return DeferredReceive(result.received, gone + result.not_found)


def _count(groups: list[PendingGroup]) -> int:
    return sum(group.count for group in groups)


_TERMINATED = "terminated"
_DEADLINE = "max_duration"


class _Stopped(Exception):
    """Internal: the commit stops between two Service Bus calls (terminate or Max Duration)."""


@dataclass
class _GroupProgress:
    """How far the commit of one group got: every sequence number below ``next_seq`` is deleted
    (chunks go in ascending order), so ``group.tail(next_seq)`` is what is still pending."""

    next_seq: int = 0


def _receiver_profile(connector: ServiceBusConnector, receive_mode: ServiceBusReceiveMode) -> dict[str, Any]:
    """The §6.2 profile of every receiver outside the receive loop: one message of prefetch, no
    keep-alive thread, the row's client identifier."""
    return {
        "receive_mode": receive_mode,
        "prefetch_count": 1,
        "keep_alive": 0,
        "client_identifier": connector.client_identifier,
    }


class PendingCommitter:
    """H5: delete this row's stored pending set (spec §6.3). ``commit`` returns the groups carried
    forward into the new pending set -- those whose session another receiver holds."""

    def __init__(
        self,
        connector: ServiceBusConnector,
        *,
        configured: EntityRef,
        stats: RunStats,
        info: EntityInfo | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._connector = connector
        self._configured = configured
        self._stats = stats
        self._info = info  # None: no peek existence check, every missing number is bisected out
        self._stored_in_partition_zero = False  # set per commit: see ``_all_in_partition_zero``
        self._sleep = sleep or stats.pause
        self._stopped: str | None = None  # why the commit stopped early, once it did
        self._stopped_left = 0  # messages carried forward because Max Duration ran out

    def _stop_reason(self) -> str | None:
        """Why the commit must stop before its next call: terminate wins over Max Duration."""
        if self._stats.terminate.is_set():
            return _TERMINATED
        if self._stats.deadline_reached():
            return _DEADLINE
        return None

    def commit(self, pending: list[PendingEntity]) -> list[PendingEntity]:
        """Delete the stored pending set. Returns what the new pending set must carry: the groups whose
        session another receiver holds and, when Max Duration ran out, everything not yet deleted."""
        work = [entity for entity in pending if any(group.ranges for group in entity.groups)]
        if not work:
            return []
        committed, already_gone = self._stats.committed, self._stats.already_gone
        self._stored_in_partition_zero = self._all_in_partition_zero(work)
        carried: list[PendingEntity] = []
        client = self._connector.commit_client()  # created only when there is something to delete
        try:
            for pending_entity in work:
                if self._stopped is None:
                    self._stopped = self._stop_reason()
                if self._stopped is not None:
                    left = [group for group in pending_entity.groups if group.ranges]
                    groups = self._carry_stopped(left)
                else:
                    groups = self._commit_entity(client, pending_entity)
                if groups:
                    carried.append(
                        PendingEntity(
                            entity=pending_entity.entity, groups=groups, deferred_at_utc=pending_entity.deferred_at_utc
                        )
                    )
        finally:
            client.close()
        logger.info(
            "Deleted %d message(s) deferred by the previous run; %d were already gone.",
            self._stats.committed - committed,
            self._stats.already_gone - already_gone,
        )
        if self._stopped == _DEADLINE:
            self._warn(
                "commit_deadline",
                f"Max Duration ({self._stats.max_duration_seconds:.0f} s, counted from the start of the run) was "
                f"reached while deleting the messages deferred by the previous run: deleted "
                f"{self._stats.committed - committed}, {self._stopped_left} still pending. They stay DEFERRED and "
                "the next run deletes them first.",
            )
        return carried

    def _carry_stopped(self, groups: list[PendingGroup]) -> list[PendingGroup]:
        """Groups left undeleted when the commit stopped: carried forward on Max Duration (the new
        pending set owns them), dropped on terminate (a terminated run saves no state)."""
        if self._stopped != _DEADLINE:
            return []
        count = _count(groups)
        self._stats.carried_forward += count
        self._stopped_left += count
        return groups

    def _commit_entity(self, client: ServiceBusClient, pending_entity: PendingEntity) -> list[PendingGroup]:
        """Commit every group of one stored entity; returns its session-locked (carried) groups."""
        ref = pending_entity.entity_ref()
        groups = [group for group in pending_entity.groups if group.ranges]
        carried: list[PendingGroup] = []
        undeleted: list[PendingGroup] = []  # carried because the commit stopped, not because of a session
        for index, group in enumerate(groups):
            if self._stopped is None:
                self._stopped = self._stop_reason()
            if self._stopped is not None:
                undeleted.extend(self._carry_stopped(groups[index:]))
                break
            progress = _GroupProgress()
            try:
                self._delete_group(client, ref, group, progress)
            except _Stopped:
                undeleted.extend(self._carry_stopped([group.tail(progress.next_seq), *groups[index + 1 :]]))
                break
            except RunStopped:
                self._stopped = _TERMINATED
                break
            except SessionCannotBeLockedError:
                left = group.tail(progress.next_seq)
                carried.append(left)
                self._stats.carried_forward += left.count
            except (*_STALE_ERRORS, UserException) as error:
                # UserException: `open_receiver`'s EntityPath mismatch -- a connection string scoped to
                # another entity can no longer read the stored one.
                if ref == self._configured:
                    if isinstance(error, UserException):
                        raise
                    raise to_user_exception(error, ref.path, self._connector.secrets) from error
                self._drop_stale(ref, group.tail(progress.next_seq).count + _count(groups[index + 1 :]))
                break  # the entity's remaining groups are just as unreadable
            except TRANSIENT_ERRORS as error:
                # Only what is still pending: earlier chunks / groups of this entity are already deleted.
                left = _count(carried) + group.tail(progress.next_seq).count + _count(groups[index + 1 :])
                raise UserException(
                    f"Could not delete the {left} message(s) deferred by the previous run on '{ref.path}': "
                    f"{redact_secrets(str(error), self._connector.secrets)}. Nothing was extracted in this run and "
                    "the state is unchanged; the next run retries."
                ) from error
            except ServiceBusError as error:
                raise to_user_exception(error, ref.path, self._connector.secrets) from error
        if carried:
            sessions = ", ".join(f"'{group.session_id}'" for group in carried)
            self._warn(
                "commit_session_locked",
                f"{_count(carried)} message(s) deferred by the previous run on '{ref.path}' could not be deleted "
                f"because another receiver holds their session ({sessions}); they stay DEFERRED and are carried "
                "forward to the next run.",
            )
        return carried + undeleted

    def _delete_group(
        self, client: ServiceBusClient, ref: EntityRef, group: PendingGroup, progress: _GroupProgress
    ) -> None:
        """Delete ``group`` on one RECEIVE_AND_DELETE receiver in ascending chunks of
        ``commit_chunk_size``, generated from its ranges one chunk at a time. ``progress`` moves past a
        chunk only once its call returned, so when this raises ``group.tail(progress.next_seq)`` is
        exactly what is not yet deleted. Opening the receiver and its first call also retry a session
        held by another receiver (``SessionCannotBeLockedError``)."""
        terminated = self._stats.terminate.is_set
        checked = self._peek_checkable(ref, group)
        receive = receive_deferred_checked if checked else receive_deferred_bisect
        stop_kwargs = {"should_stop": lambda: self._stop_reason() is not None} if checked else {}
        receiver = with_transient_retry(
            partial(self._open_receiver, client, ref, group.session_id),
            sleep=self._sleep,
            extra=_SESSION_LOCKED,
            terminated=terminated,
        )
        with closing(receiver):
            extra = _SESSION_LOCKED
            for chunk in batched(group.iter_sequence_numbers(), commit_chunk_size(group.max_body_bytes)):
                self._stopped = self._stop_reason()
                if self._stopped is not None:
                    raise _Stopped
                try:
                    received, gone = receive(
                        receiver, list(chunk), sleep=self._sleep, extra=extra, terminated=terminated, **stop_kwargs
                    )
                except _Stopped:
                    self._stopped = self._stop_reason()
                    raise
                extra = ()
                self._stats.committed += len(received)
                self._stats.already_gone += len(gone)
                progress.next_seq = chunk[-1] + 1

    def _all_in_partition_zero(self, work: list[PendingEntity]) -> bool:
        """True when every stored number of every group of the configured entity is in partition 0 (a
        range lies in one partition when both its ends do). Computed once per commit from the whole input
        set: a partitioned entity's state can hold a partition-0 group next to other partitions."""
        for entity in work:
            if entity.entity_ref() != self._configured:
                continue
            for group in entity.groups:
                for start, end in group.ranges:
                    if start <= end and (partition_of(start) != 0 or partition_of(end) != 0):
                        return False
        return True

    def _peek_checkable(self, ref: EntityRef, group: PendingGroup) -> bool:
        """The peek existence check applies only to the configured plain entity: not a sub-queue, no
        session, not partitioned (explicit-sequence peek is unreliable there [live, design 6.4]). Known
        metadata decides; when it is unknown the entity counts as plain only if no partition other than 0
        was seen and every stored number of the configured entity is in partition 0."""
        return (
            self._info is not None
            and ref == self._configured
            and not ref.is_sub_queue
            and group.session_id is None
            and (
                self._info.partitioned is False
                or (
                    self._info.partitioned is None
                    and not self._info.seen_partitioned
                    and self._stored_in_partition_zero
                )
            )
            and next(group.iter_sequence_numbers(), None) is not None  # empty ranges: nothing to check
        )

    def _open_receiver(self, client: ServiceBusClient, ref: EntityRef, session_id: str | None) -> Any:
        """Open (attach) the group's receiver, so entity and session errors surface here. A sub-queue
        has no sessions: a dead-lettered session message keeps its ``session_id``, but the SDK refuses
        ``session_id`` together with ``sub_queue``."""
        kwargs = _receiver_profile(self._connector, ServiceBusReceiveMode.RECEIVE_AND_DELETE)
        if session_id is not None and not ref.is_sub_queue:
            kwargs["session_id"] = session_id
        receiver = ref.open_receiver(client, row_key=self._connector.uses_row_connection_string, **kwargs)
        try:
            return receiver.__enter__()
        except Exception:
            receiver.close()
            raise

    def _drop_stale(self, ref: EntityRef, count: int) -> None:
        self._stats.dropped_stale += count
        self._warn(
            "commit_stale_entity",
            f"{count} message(s) deferred by an earlier run stay DEFERRED on '{ref.path}' because that entity is "
            "gone or no longer readable with these credentials; run a defer-commit row on that entity to recover "
            "them.",
        )

    def _warn(self, key: str, message: str) -> None:
        """``RunStats.warn`` logs a key once per run; a second entity under the same key is still
        named in the log, so no stranded deferral goes unmentioned."""
        if key in self._stats.warnings:
            logger.warning("%s", message)
        else:
            self._stats.warn(key, message)


# --- H3: orphan scan (C2) and foreign-deferral probe (C1 / C3) --------------------------------------


def k_stop(batch_size: int, buffered: int) -> int:
    """The plain-entity orphan scan stops after this many consecutive qualifying messages (§6.4)."""
    # K derivation (spec §6.4 step 4): a currently-locked message peeks exactly like a never-delivered
    # one [live], so K must exceed the largest cluster of locked messages an earlier run can leave in
    # front of its later deferrals. One connection interruption leaves at most one batch plus the local
    # buffer locked: batch_size + buffered (the buffer bound, link credit included). The no-progress guard
    # (§6.5) fails a run interrupted twice without progress, and in C2 every written row is deferred,
    # which breaks a locked cluster -- so no cluster exceeds that bound and the factor 2 is margin.
    # 100 is the floor for small batches.
    return max(100, 2 * (batch_size + buffered))


def is_qualifying(message: Any, now: datetime) -> bool:
    """A message that counts toward the K stop: ``ACTIVE``, never delivered, not expired and never
    scheduled (§6.4 steps 3-4). An expired, not yet purged message still peeks ``ACTIVE`` with
    ``delivery_count`` 0 [live]."""
    expires_at = message.expires_at_utc
    return (
        message.state == ServiceBusMessageState.ACTIVE
        and (message.delivery_count or 0) == 0
        and (expires_at is None or expires_at > now)
        # An activated scheduled message keeps its scheduled_enqueue_time_utc [live, Phase 7] (and can
        # even report SCHEDULED on 7.14.3), so the property alone marks it as once-scheduled -- skipped.
        and message.scheduled_enqueue_time_utc is None
    )


def _peek_lock_receiver(connector: ServiceBusConnector, entity: EntityRef, client: ServiceBusClient) -> Any:
    """A PEEK_LOCK receiver for the entity: the peek receiver (a peek locks nothing) on the receive
    client, and the orphan-recovery receiver (a deferred receive locks the message) on the commit client."""
    return entity.open_receiver(
        client,
        row_key=connector.uses_row_connection_string,
        **_receiver_profile(connector, ServiceBusReceiveMode.PEEK_LOCK),
    )


class _Stop(Enum):
    """Why the orphan scan ended before the K rule or the end of the entity."""

    TERMINATED = "terminated"  # no count, no summary: the run is going away
    DEADLINE = "max_duration"
    STATE_BUDGET = "state_budget"
    MAX_MESSAGES = "max_messages"  # the recovered orphans used up the run's Max Messages
    CAP = "cap"  # ``ORPHAN_PAGE_CAP`` pages in a row without a recoverable orphan


class OrphanScanner:
    """H3 (C2 only, after H5): recover the deferrals no state owns (spec §6.4). Session entities
    cannot be scanned on 7.14.3 (a WARNING instead); partitioned entities and sub-queues get a
    best-effort full scan; plain entities stop after ``k_stop`` consecutive qualifying
    messages. Every scan stops after ``ORPHAN_PAGE_CAP`` consecutive pages of ``ORPHAN_PAGE_SIZE``
    without a recoverable orphan, at Max Duration, at the state budget and on terminate; every such
    stop but the last logs one WARNING with what was recovered and what is left."""

    def __init__(
        self,
        connector: ServiceBusConnector,
        *,
        entity: EntityRef,
        info: EntityInfo,
        session_enabled: bool,
        batch_size: int,
        buffered: int,
        processor: BatchProcessor,
        stats: RunStats,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] | None = None,
        owned: Callable[[int], bool] | None = None,
        state_size: Callable[[], int] | None = None,
        max_messages: int = 0,
    ) -> None:
        self._connector = connector
        self._entity = entity
        self._info = info
        self._max_messages = max_messages  # the run's Max Messages (0: no limit); recovered orphans count
        self._state_size = state_size  # the projected output state: recovery stops at STATE_BUDGET_BYTES
        self._session_enabled = session_enabled
        self._batch_size = batch_size
        self._buffered = buffered
        self._processor = processor
        self._stats = stats
        self._clock = clock or (lambda: datetime.now(UTC))
        self._sleep = sleep or stats.pause
        self._commit_client: ServiceBusClient | None = None  # created at the first orphan
        # Deferred sequence numbers a state owns (the previous run's set the commit carried forward): the
        # count-only continuation must not call them orphans.
        self._owned = owned or (lambda seq: False)
        self._recovered: set[int] = set()  # recovered by this scan: re-deferred, so still DEFERRED
        self._next_seq = 1  # where the next page starts (plain entities)
        self._consecutive = 0  # the K rule's run of qualifying messages
        self._idle_pages = 0  # consecutive pages without a recoverable orphan
        self._last_seq = 0  # the last sequence number a peek returned
        self._left = 0  # orphans seen and not recovered (set once the scan is cut short)
        self._k_reached = False

    def scan(self) -> None:
        path = self._entity.path
        if self._session_enabled:
            self._stats.warn(
                "orphan_sessions",
                f"Orphan recovery is not available for session entities: deferrals of a failed defer-commit run on "
                f"'{path}' stay DEFERRED until recovered manually.",
            )
            return
        try:
            with (
                self._connector.receive_client() as client,
                _peek_lock_receiver(self._connector, self._entity, client) as peeker,
            ):
                stop = self._scan_pages(peeker)
                bound_hit = False
                counted = stop in (_Stop.DEADLINE, _Stop.STATE_BUDGET, _Stop.MAX_MESSAGES)
                if counted and not self._stats.terminate.is_set() and not self._k_reached:
                    bound_hit = self._count_remaining(peeker)
        except ServiceBusError as error:
            raise to_user_exception(error, path, self._connector.secrets) from error
        finally:
            if self._commit_client is not None:
                self._commit_client.close()
                self._commit_client = None
        self._warn_guarded()
        if stop is None or stop is _Stop.TERMINATED or self._stats.terminate.is_set():
            return
        self._stats.orphans_left = self._left
        recovered = self._stats.orphans_recovered
        left = f"{'at least' if bound_hit else 'about'} {self._left} still wait in '{path}'"
        if stop is _Stop.DEADLINE:
            self._stats.warn(
                "orphan_scan_deadline",
                f"Max Duration ({self._stats.max_duration_seconds:.0f} s, counted from the start of the run) was "
                f"reached during the orphan scan: recovered {recovered} orphaned deferred message(s); {left}; the "
                "next run continues before it reads new messages.",
            )
        elif stop is _Stop.MAX_MESSAGES:
            self._stats.warn(
                "orphan_scan_max_messages",
                f"Max Messages ({self._max_messages}) was reached during the orphan scan (recovered orphans count "
                f"against it): recovered {recovered} orphaned deferred message(s); {left}; the next run continues "
                "before it reads new messages.",
            )
        elif stop is _Stop.STATE_BUDGET:
            self._stats.warn(
                "orphan_scan_state_budget",
                f"The state this defer-commit run would save reached the {STATE_BUDGET_BYTES // 1024} KiB state "
                "budget (Keboola keeps about 1 MB of state per configuration) during the orphan scan: recovered "
                f"{recovered} orphaned deferred message(s); {left}; the next run deletes this run's deferrals first "
                "and continues recovering.",
            )
        else:
            self._stats.warn(
                "orphan_scan_incomplete",
                f"Defer-commit orphan scan incomplete on '{path}': recovered {recovered} orphaned deferred "
                f"message(s); the scan stopped after {ORPHAN_PAGE_CAP} pages ({ORPHAN_PAGE_CAP * ORPHAN_PAGE_SIZE} "
                f"messages) in a row without a recoverable orphan, so '{path}' was not checked after sequence "
                f"number {self._last_seq} and deferrals further back may still wait; the next run does not look "
                "further back either unless it recovers orphans earlier in the entity.",
            )

    def _stop_reason(self) -> _Stop | None:
        """Terminate wins over Max Duration; the state budget is checked last."""
        if self._stats.terminate.is_set():
            return _Stop.TERMINATED
        if self._stats.deadline_reached():
            return _Stop.DEADLINE
        if self._state_size is not None and self._state_size() >= STATE_BUDGET_BYTES:
            return _Stop.STATE_BUDGET
        return None

    def _scan_pages(self, peeker: Any) -> _Stop | None:
        """Peek page by page, recovering each page's orphans. ``None`` once the scan stopped by itself (K
        rule or the end of the entity); otherwise why it stopped (``_left`` then holds the orphans of the
        current page that were not recovered)."""
        k = k_stop(self._batch_size, self._buffered)
        while True:
            if self._stats.should_stop():
                return _Stop.TERMINATED if self._stats.terminate.is_set() else _Stop.DEADLINE
            # Cursor mode (sequence_number=0) on partitioned entities: explicit paging missed
            # partitions, cursor mode visited all of them [live].
            start = 0 if self._info.is_partitioned else self._next_seq
            self._best_effort()
            page = peeker.peek_messages(ORPHAN_PAGE_SIZE, sequence_number=start)
            if not page:
                return None
            now = self._clock()
            orphans: list[int] = []
            for message in page:
                seq = message.sequence_number
                self._info.note_sequence_number(seq)  # a heuristic flip to partitioned: best-effort from here
                if message.state == ServiceBusMessageState.DEFERRED:
                    self._consecutive = 0
                    if seq in self._recovered or self._owned(seq):
                        continue  # a state owns it (a commit cut short carried it): never an orphan
                    if (message.delivery_count or 0) >= self._info.orphan_guard_threshold:
                        self._stats.orphans_guarded.append(seq)
                    else:
                        orphans.append(seq)
                elif not self._best_effort() and is_qualifying(message, now):
                    self._consecutive += 1
                    if self._consecutive >= k:
                        self._k_reached = True
                        break
            self._next_seq = page[-1].sequence_number + 1
            self._last_seq = page[-1].sequence_number
            unrecovered, stop = self._recover(orphans)
            if unrecovered:
                self._left += len(unrecovered)
                return stop
            if self._k_reached:
                return None
            self._idle_pages = 0 if orphans else self._idle_pages + 1
            if self._idle_pages >= ORPHAN_PAGE_CAP:
                return _Stop.CAP

    def _count_remaining(self, peeker: Any) -> bool:
        """After Max Duration: keep peeking (no receive, no settle) from where the scan stopped, by the same
        K / end-of-entity rule and at most ``ORPHAN_PAGE_CAP`` pages, counting the DEFERRED messages no state
        owns into ``_left``. True when the page bound ended the count (the number is then a lower bound)."""
        k = k_stop(self._batch_size, self._buffered)
        began = self._stats.now()
        for _ in range(ORPHAN_PAGE_CAP):
            if self._stats.terminate.is_set():
                return False
            if self._stats.now() - began >= COUNT_BUDGET_SECONDS:
                return True
            start = 0 if self._info.is_partitioned else self._next_seq
            try:
                page = peeker.peek_messages(ORPHAN_PAGE_SIZE, sequence_number=start)
            except (ServiceBusError, OSError) as error:
                # The count is a courtesy: the run must still import and save its state.
                logger.info(
                    "The count of the orphans left stopped: %s.", redact_secrets(str(error), self._connector.secrets)
                )
                return True
            if not page:
                return False
            now = self._clock()
            for message in page:
                seq = message.sequence_number
                self._info.note_sequence_number(seq)
                if message.state == ServiceBusMessageState.DEFERRED:
                    self._consecutive = 0
                    if (message.delivery_count or 0) < self._info.orphan_guard_threshold and not (
                        seq in self._recovered or self._owned(seq)
                    ):
                        self._left += 1
                elif not self._best_effort() and is_qualifying(message, now):
                    self._consecutive += 1
                    if self._consecutive >= k:
                        return False
            self._next_seq = page[-1].sequence_number + 1
        return True

    def _best_effort(self) -> bool:
        """Partitioned entities (known, or detected mid-scan) and sub-queues get a full capped scan
        without the K rule: it holds only per partition, and dead-lettered messages keep their original
        sequence numbers and any delivery count [live]. WARNING every run (once)."""
        if self._info.is_partitioned:
            kind = "partitioned entities"
        elif self._entity.is_sub_queue:
            kind = "dead-letter sub-queues"
        else:
            return False
        self._stats.warn(
            "orphan_best_effort",
            f"Orphan recovery is best-effort on {kind}: the scan of '{self._entity.path}' stops "
            f"after {ORPHAN_PAGE_CAP} pages ({ORPHAN_PAGE_CAP * ORPHAN_PAGE_SIZE} messages) in a row without a "
            "recoverable orphan and can miss deferrals left by a failed defer-commit run.",
        )
        return True

    def _recover(self, orphans: list[int]) -> tuple[list[int], _Stop | None]:
        """Receive the page's orphans by sequence number (PEEK_LOCK on the commit client), one
        partition per call, and run them through the batch processor: their rows are written, then
        the ``DeferSettler`` re-defers them into the new pending set. Stops before a request when the run
        is terminated, out of time, at the state budget or out of Max Messages; returns the orphans it did
        not get to and why it stopped."""
        if not orphans:
            return [], None
        if self._commit_client is None:
            self._commit_client = self._connector.commit_client()
        by_partition: dict[int, list[int]] = defaultdict(list)
        for seq in sorted(orphans):
            by_partition[partition_of(seq)].append(seq)
        size = min(COMMIT_MAX_COUNT, self._batch_size)
        chunks = [seqs[begin : begin + size] for seqs in by_partition.values() for begin in range(0, len(seqs), size)]
        # Recovery passes generation 0 and never recycles, so an unreadable-body retry would only
        # abandon the orphan (it stays DEFERRED, unrecovered): retries are off for its duration and an
        # unreadable orphan goes straight to its final disposition.
        unreadable = self._processor.unreadable
        retries_enabled, unreadable.retries_enabled = unreadable.retries_enabled, False
        handled: set[int] = set()
        stop: _Stop | None = None
        try:
            with _peek_lock_receiver(self._connector, self._entity, self._commit_client) as receiver:
                for chunk in chunks:
                    stop = self._recover_chunk(receiver, chunk, handled)
                    if stop is not None:
                        break
        finally:
            unreadable.retries_enabled = retries_enabled
        unrecovered = [seq for chunk in chunks for seq in chunk if seq not in handled]
        return unrecovered, stop

    def _recover_chunk(self, receiver: Any, chunk: list[int], handled: set[int]) -> _Stop | None:
        """Receive one chunk, in parts cut to the Max Messages allowance. Only the messages actually
        returned use the allowance: an expired or settled orphan in a part frees its slot, so the next part
        of the same chunk gets it. Before every request the stop limits are checked; returns why the
        chunk was not finished (its unattempted numbers are then not in ``handled``)."""
        cursor = 0
        while cursor < len(chunk):
            stop = self._stop_reason()
            if stop is not None:
                return stop
            part = chunk[cursor:]
            if self._max_messages > 0:
                allowance = self._max_messages - self._stats.orphans_recovered
                if allowance <= 0:
                    return _Stop.MAX_MESSAGES
                part = part[:allowance]
            try:
                received, gone = receive_deferred_bisect(
                    receiver, part, sleep=self._sleep, terminated=self._stats.terminate.is_set
                )
            except RunStopped:
                return _Stop.TERMINATED
            handled.update(part)
            cursor += len(part)
            if gone:
                logger.info(
                    "%d orphaned deferred message(s) on '%s' could no longer be received by sequence "
                    "number (settled, expired or locked meanwhile).",
                    len(gone),
                    self._entity.path,
                )
            if received:
                self._recovered.update(message.sequence_number for message in received)
                self._processor.process(receiver, received, generation=0)
                self._stats.orphans_recovered += len(received)
        return None

    def _warn_guarded(self) -> None:
        guarded = self._stats.orphans_guarded
        if not guarded:
            return
        listed = ", ".join(str(seq) for seq in guarded[:ORPHAN_GUARD_LISTED])
        self._stats.warn(
            "orphan_guard",
            f"{len(guarded)} orphaned deferred message(s) on '{self._entity.path}' were not recovered because their "
            f"delivery count is at least {self._info.orphan_guard_threshold} (the entity's max delivery count minus "
            "1) and one more deferred receive could exhaust it; they stay DEFERRED. Sequence numbers (first "
            f"{ORPHAN_GUARD_LISTED}): {listed}.",
        )


class ForeignDeferralProbe:
    """C1 / C3, after H5: one peek page from the start of the entity; ``DEFERRED`` messages there
    belong to no state of this configuration -> WARNING. Detect-only: never receives or settles."""

    def __init__(
        self,
        connector: ServiceBusConnector,
        *,
        entity: EntityRef,
        info: EntityInfo,
        session_enabled: bool,
        stats: RunStats,
    ) -> None:
        self._connector = connector
        self._entity = entity
        self._info = info
        self._session_enabled = session_enabled
        self._stats = stats

    def probe(self) -> None:
        if self._session_enabled:
            return  # a peek on a session entity needs a session
        path = self._entity.path
        start = 0 if self._info.is_partitioned else 1  # cursor mode on partitioned entities
        try:
            with (
                self._connector.receive_client() as client,
                _peek_lock_receiver(self._connector, self._entity, client) as peeker,
            ):
                page = peeker.peek_messages(ORPHAN_PAGE_SIZE, sequence_number=start)
        except ServiceBusError as error:
            raise to_user_exception(error, path, self._connector.secrets) from error
        count = sum(1 for message in page if message.state == ServiceBusMessageState.DEFERRED)
        if count:
            self._stats.warn(
                "foreign_deferrals",
                f"{count} deferred message(s) on '{path}' are not owned by this configuration's state; if they came "
                "from a failed defer-commit run of this configuration, run it once in defer-commit mode to recover "
                "them.",
            )
