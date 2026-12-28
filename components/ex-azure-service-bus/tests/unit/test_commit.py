import pytest
from azure.servicebus import NEXT_AVAILABLE_SESSION, ServiceBusReceiveMode
from azure.servicebus.exceptions import (
    MessageNotFoundError,
    MessagingEntityNotFoundError,
    ServiceBusConnectionError,
    ServiceBusError,
    ServiceBusServerBusyError,
    SessionCannotBeLockedError,
)
from keboola.component.exceptions import UserException

import commit as commit_mod
from client import ServiceBusConnector
from commit import (
    PendingCommitter,
    RunStopped,
    commit_chunk_size,
    receive_deferred_bisect,
    with_transient_retry,
)
from configuration import AuthConfiguration, EntityType, SubQueue
from entity import EntityInfo, EntityRef
from state import PendingSetBuilder
from stats import RunStats
from tests.fakes.broker import FakeReceiver

SAS = "Endpoint=sb://ns.servicebus.windows.net/;SharedAccessKeyName=k;SharedAccessKey=c2VjcmV0"
Q = EntityRef(EntityType.QUEUE, "q", None, None, SubQueue.NONE)


def connector() -> ServiceBusConnector:
    return ServiceBusConnector(AuthConfiguration(**{"#connection_string": SAS}), "kbc-test")


def deferred(entity_fake, n, **send):
    seqs = [entity_fake.send(b"x", **send) for _ in range(n)]
    for s in seqs:
        entity_fake.defer_existing(s)
    return seqs


def pending_for(ref, seqs, session_id=None, body_bytes=10):
    b = PendingSetBuilder()
    for s in seqs:
        b.add(ref, s, session_id, body_bytes)
    return b.build("2026-09-23 10:00:00.000000")  # an earlier run's pre-P4-17 form: carried as stored


def committer(sleeps=None, configured=Q, stats=None, info=None):
    stats = stats or RunStats(mode="complete")
    return PendingCommitter(
        connector(),
        configured=configured,
        stats=stats,
        info=info,
        sleep=(sleeps.append if sleeps is not None else lambda s: None),
    ), stats


def test_chunk_size():
    assert commit_chunk_size(10) == 250
    assert commit_chunk_size(8 * 1024 * 1024) == 2
    assert commit_chunk_size(100 * 1024 * 1024) == 1


def test_commit_plain_in_chunks_of_250(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 600)
    c, stats = committer()
    assert c.commit(pending_for(Q, seqs)) == []
    assert q.sequence_numbers() == [] and stats.committed == 600
    calls = [op for op, _ in broker.calls if op == "receive_deferred_messages"]
    assert len(calls) == 3


def test_commit_uses_retry_total_zero_client(broker):
    q = broker.add_queue("q")
    c, _ = committer()
    c.commit(pending_for(Q, deferred(q, 1)))
    assert any(client.kwargs.get("retry_total") == 0 for client in broker.clients)


def test_byte_cap_chunks(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 5)
    c, _ = committer()
    c.commit(pending_for(Q, seqs, body_bytes=8 * 1024 * 1024))
    assert len([op for op, _ in broker.calls if op == "receive_deferred_messages"]) == 3


def test_partitions_committed_separately(broker):
    p = broker.add_queue("p", partitioned=True)
    ref = EntityRef(EntityType.QUEUE, "p", None, None, SubQueue.NONE)
    seqs = [p.send(b"x", partition=i % 3) for i in range(9)]
    for s in seqs:
        p.defer_existing(s)
    c, stats = committer(configured=ref)
    c.commit(pending_for(ref, seqs))
    assert p.sequence_numbers() == [] and stats.committed == 9


def test_not_found_is_already_gone(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 4)
    c, stats = committer()
    c.commit(pending_for(Q, seqs + [9999]))
    assert stats.committed == 4 and stats.already_gone == 1


def test_bisect_directly(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 3)
    from azure.servicebus import ServiceBusReceiveMode

    client = connector().commit_client()
    with client.get_queue_receiver(
        "q", receive_mode=ServiceBusReceiveMode.RECEIVE_AND_DELETE, prefetch_count=1, keep_alive=0
    ) as r:
        result = receive_deferred_bisect(r, [seqs[0], 777, seqs[1], seqs[2]], sleep=lambda s: None)
    assert sorted(m.sequence_number for m in result.received) == seqs and result.not_found == [777]
    received, gone = result  # still unpacks like the pair it is
    assert len(received) == 3 and gone == [777]


def test_transient_retry_then_success(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 2)
    broker.inject_commit_errors([ServiceBusServerBusyError(message="busy")])
    sleeps: list[float] = []
    c, stats = committer(sleeps)
    c.commit(pending_for(Q, seqs))
    assert sleeps == [2] and stats.committed == 2


def test_transient_exhausted_fails_run_state_intact(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 2)
    broker.inject_commit_errors([ServiceBusServerBusyError(message="busy")] * 4)
    sleeps: list[float] = []
    c, _ = committer(sleeps)
    with pytest.raises(UserException, match="next run retries"):
        c.commit(pending_for(Q, seqs))
    assert sleeps == [2, 4, 8] and all(q.state_of(s) == "DEFERRED" for s in seqs)


def test_session_group_committed(broker):
    s = broker.add_queue("s", sessions=True)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.NONE)
    seqs = deferred(s, 2, session_id="A")
    c, stats = committer(configured=ref)
    c.commit(pending_for(ref, seqs, session_id="A"))
    assert s.sequence_numbers() == [] and stats.committed == 2


def test_session_locked_is_carried_forward(broker):
    s = broker.add_queue("s", sessions=True)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.NONE)
    seqs = deferred(s, 1, session_id="A")
    s.send(b"active", session_id="A")
    holder = (
        connector()
        .receive_client()
        .get_queue_receiver("s", session_id=NEXT_AVAILABLE_SESSION, prefetch_count=1, keep_alive=0)
    )
    holder.receive_messages()  # holds session A
    c, stats = committer(configured=ref)
    carried = c.commit(pending_for(ref, seqs, session_id="A"))
    assert carried and carried[0].groups[0].session_id == "A" and stats.carried_forward == 1
    assert "commit_session_locked" in stats.warnings


def test_stale_entity_dropped_with_warning(broker):
    broker.add_queue("q")
    old = EntityRef(EntityType.QUEUE, "gone", None, None, SubQueue.NONE)
    c, stats = committer(configured=Q)
    assert c.commit(pending_for(old, [1, 2])) == []
    assert stats.dropped_stale == 2 and "commit_stale_entity" in stats.warnings


def test_configured_entity_missing_is_user_exception(broker):
    c, _ = committer(configured=Q)
    with pytest.raises(UserException):
        c.commit(pending_for(Q, [1]))


# --- beyond the brief ------------------------------------------------------------------------------


def _failing(errors: list[Exception], result: str = "ok"):
    """A callable raising each of ``errors`` once, then returning ``result``; ``calls`` counts attempts."""
    calls: list[int] = []

    def fn() -> str:
        calls.append(1)
        if errors:
            raise errors.pop(0)
        return result

    return fn, calls


def test_with_transient_retry_backs_off_then_reraises():
    fn, calls = _failing([ServiceBusConnectionError(message="down")] * 5)
    sleeps: list[float] = []
    with pytest.raises(ServiceBusConnectionError):
        with_transient_retry(fn, sleep=sleeps.append)
    assert len(calls) == 4 and sleeps == [2, 4, 8]


def test_with_transient_retry_extra_is_retried_and_other_errors_are_not():
    fn, calls = _failing([SessionCannotBeLockedError(message="held")])
    assert with_transient_retry(fn, sleep=lambda s: None, extra=(SessionCannotBeLockedError,)) == "ok"
    assert len(calls) == 2
    fn, calls = _failing([SessionCannotBeLockedError(message="held")])
    with pytest.raises(SessionCannotBeLockedError):
        with_transient_retry(fn, sleep=lambda s: None)
    fn, calls = _failing([MessageNotFoundError(message="gone")])
    with pytest.raises(MessageNotFoundError):
        with_transient_retry(fn, sleep=lambda s: None)
    assert len(calls) == 1


def test_nothing_to_commit_opens_no_client(broker):
    c, stats = committer()
    assert c.commit([]) == [] and broker.clients == []
    empty = pending_for(Q, [])
    assert c.commit(empty) == [] and broker.clients == [] and stats.committed == 0


def test_commit_receiver_profile_order_and_cleanup(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 5)
    c, _ = committer()
    c.commit(pending_for(Q, seqs, body_bytes=8 * 1024 * 1024))
    (receiver,) = broker.receivers
    assert receiver.kwargs == {
        "receive_mode": ServiceBusReceiveMode.RECEIVE_AND_DELETE,
        "prefetch_count": 1,
        "keep_alive": 0,
        "client_identifier": "kbc-test",
    }
    calls = [details for op, details in receiver.operations if op == "receive_deferred_messages"]
    assert [call["sequence_numbers"] for call in calls] == [seqs[0:2], seqs[2:4], seqs[4:]]
    assert all(call["timeout"] == 60 for call in calls)
    assert len(broker.clients) == 1 and broker.clients[0].closed and receiver.closed


def test_transient_exhausted_message_is_redacted_and_client_closed(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 2)
    broker.inject_commit_errors([ServiceBusServerBusyError(message="busy SharedAccessKey=c2VjcmV0")] * 4)
    c, _ = committer()
    with pytest.raises(UserException) as raised:
        c.commit(pending_for(Q, seqs))
    text = str(raised.value)
    assert "Could not delete the 2 message(s) deferred by the previous run on 'q'" in text
    assert "SharedAccessKey=***" in text and "c2VjcmV0" not in text
    assert "Nothing was extracted in this run and the state is unchanged" in text
    assert all(client.closed for client in broker.clients) and all(r.closed for r in broker.receivers)


def test_session_locked_carry_keeps_group_and_retries_open(broker):
    s = broker.add_queue("s", sessions=True)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.NONE)
    seqs = deferred(s, 2, session_id="A")
    s.send(b"active", session_id="A")
    holder = (
        connector()
        .receive_client()
        .get_queue_receiver("s", session_id=NEXT_AVAILABLE_SESSION, prefetch_count=1, keep_alive=0)
    )
    holder.receive_messages()
    sleeps: list[float] = []
    c, stats = committer(sleeps, configured=ref)
    (carried,) = c.commit(pending_for(ref, seqs, session_id="A", body_bytes=77))
    (group,) = carried.groups
    assert list(group.iter_sequence_numbers()) == seqs and group.max_body_bytes == 77
    assert carried.deferred_at_utc == "2026-09-23 10:00:00.000000" and carried.entity_ref() == ref
    assert sleeps == [2, 4, 8] and stats.carried_forward == 2 and stats.committed == 0
    assert all(s.state_of(seq) == "DEFERRED" for seq in seqs)
    assert "'A'" in stats.warnings["commit_session_locked"]


def test_stale_entity_drops_every_group_with_one_warning(broker):
    broker.add_queue("q")
    old = EntityRef(EntityType.QUEUE, "gone", None, None, SubQueue.NONE)
    in_two_partitions = [(51 << 48) | 1, (52 << 48) | 1, (52 << 48) | 2]
    c, stats = committer(configured=Q)
    assert c.commit(pending_for(old, in_two_partitions)) == []
    assert stats.dropped_stale == 3
    assert stats.warnings["commit_stale_entity"].startswith(
        "3 message(s) deferred by an earlier run stay DEFERRED on 'gone'"
    )


def test_stale_entity_outside_an_entity_scoped_sas_is_dropped(broker):
    broker.add_queue("q")
    broker.add_queue("old")
    scoped = ServiceBusConnector(AuthConfiguration(**{"#connection_string": SAS + ";EntityPath=q"}), "kbc-test")
    stats = RunStats(mode="complete")
    old = EntityRef(EntityType.QUEUE, "old", None, None, SubQueue.NONE)
    committer_ = PendingCommitter(scoped, configured=Q, stats=stats, sleep=lambda s: None)
    assert committer_.commit(pending_for(old, [1])) == []
    assert stats.dropped_stale == 1 and "commit_stale_entity" in stats.warnings


def test_configured_entity_auth_error_names_the_entity(broker):
    c, _ = committer(configured=Q)
    with pytest.raises(UserException, match="Authentication to Azure Service Bus failed for 'q'"):
        c.commit(pending_for(Q, [1]))
    assert all(client.closed for client in broker.clients)


def test_sub_queue_group_commits_without_a_session(broker):
    s = broker.add_queue("s", sessions=True)
    seq = s.send(b"x", session_id="A")
    s.dead_letter_existing(seq, "r", "d")
    s.dead_letter.defer_existing(seq)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.DEAD_LETTER)
    c, stats = committer(configured=ref)
    assert c.commit(pending_for(ref, [seq], session_id="A")) == []
    assert s.dead_letter.sequence_numbers() == [] and stats.committed == 1
    assert "session_id" not in broker.receivers[0].kwargs


def _fail_deferred_call(monkeypatch, on_call: int, error: Exception, times: int = 1) -> None:
    """The ``on_call``-th ``receive_deferred_messages`` (1-based) and the ``times - 1`` calls after
    it raise ``error`` instead."""
    original = FakeReceiver.receive_deferred_messages
    calls: list[int] = []

    def flaky(self, sequence_numbers, **kwargs):
        calls.append(1)
        if on_call <= len(calls) < on_call + times:
            raise error
        return original(self, sequence_numbers, **kwargs)

    monkeypatch.setattr(FakeReceiver, "receive_deferred_messages", flaky)


def test_session_lock_lost_mid_group_carries_only_the_undeleted_tail(broker, monkeypatch):
    s = broker.add_queue("s", sessions=True)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.NONE)
    seqs = deferred(s, 600, session_id="A")
    _fail_deferred_call(monkeypatch, 2, SessionCannotBeLockedError(message="held"))
    c, stats = committer(configured=ref)
    (carried,) = c.commit(pending_for(ref, seqs, session_id="A"))
    assert carried.groups[0].ranges == [[seqs[250], seqs[-1]]]  # the failed chunk and everything after it
    assert stats.committed == 250 and stats.carried_forward == 350
    assert s.sequence_numbers() == seqs[250:]


def test_stale_entity_mid_group_drops_the_rest_and_later_groups(broker, monkeypatch):
    broker.add_queue("q")
    old = broker.add_queue("old")
    old_ref = EntityRef(EntityType.QUEUE, "old", None, None, SubQueue.NONE)
    seqs = deferred(old, 300)
    pending = pending_for(old_ref, [*seqs, (52 << 48) | 1, (52 << 48) | 2])  # a second partition group
    _fail_deferred_call(monkeypatch, 2, MessagingEntityNotFoundError(message="gone"))
    c, stats = committer(configured=Q)
    assert c.commit(pending) == []
    assert stats.committed == 250 and stats.dropped_stale == 50 + 2


def test_transient_exhausted_mid_entity_reports_only_the_undeleted_rest(broker, monkeypatch):
    q = broker.add_queue("q")
    seqs = deferred(q, 300)
    pending = pending_for(Q, [*seqs, (52 << 48) | 1, (52 << 48) | 2])  # a second partition group
    _fail_deferred_call(monkeypatch, 2, ServiceBusServerBusyError(message="busy"), times=4)  # 1 try + 3 retries
    c, stats = committer()
    with pytest.raises(UserException, match=r"Could not delete the 52 message\(s\)"):
        c.commit(pending)
    assert stats.committed == 250 and q.sequence_numbers() == seqs[250:]


def test_other_service_bus_error_is_mapped(broker):
    q = broker.add_queue("q")
    c, _ = committer(configured=Q)
    with pytest.raises(UserException, match="disable Sessions"):
        c.commit(pending_for(Q, deferred(q, 1), session_id="A"))


# --- Max Duration and terminate during the commit (CFTL-1157 part 3) -------------------------------


def clocked_stats(broker, limit=60.0):
    return RunStats(mode="defer_commit", monotonic=lambda: broker.clock.now().timestamp(), max_duration_seconds=limit)


def after_each_receive(monkeypatch, action):
    original = commit_mod.receive_deferred_bisect
    calls = [0]

    def wrapped(*args, **kwargs):
        result = original(*args, **kwargs)
        calls[0] += 1
        action(calls[0])
        return result

    monkeypatch.setattr(commit_mod, "receive_deferred_bisect", wrapped)


def carried_seqs(carried):
    return sorted(s for e in carried for g in e.groups for s in g.iter_sequence_numbers())


def test_deadline_in_the_commit_carries_the_rest_and_the_next_run_deletes_it(broker, monkeypatch, caplog):
    q = broker.add_queue("q")
    seqs = deferred(q, 600)
    stats = clocked_stats(broker)
    c, _ = committer(stats=stats)
    original = commit_mod.receive_deferred_bisect
    after_each_receive(monkeypatch, lambda n: broker.clock.advance(61) if n == 1 else None)
    carried = c.commit(pending_for(Q, seqs))
    assert stats.committed == 250 and stats.carried_forward == 350
    assert carried_seqs(carried) == seqs[250:]
    (warning,) = [r.getMessage() for r in caplog.records if "Max Duration" in r.getMessage()]
    assert "(60 s, counted from the start of the run)" in warning and "deleted 250, 350 still pending" in warning
    assert q.sequence_numbers() == seqs[250:]  # the rest stays DEFERRED
    # the next run: a new pending set built from the carry is deleted first
    monkeypatch.setattr(commit_mod, "receive_deferred_bisect", original)
    c2, stats2 = committer()
    assert c2.commit(carried) == [] and stats2.committed == 350 and q.sequence_numbers() == []


def test_deadline_before_the_commit_carries_everything_without_a_call(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 300)
    stats = clocked_stats(broker)
    broker.clock.advance(61)
    c, _ = committer(stats=stats)
    carried = c.commit(pending_for(Q, seqs))
    assert carried_seqs(carried) == seqs and stats.carried_forward == 300 and stats.committed == 0
    assert not [op for op, _ in broker.calls if op == "receive_deferred_messages"]


def test_deadline_carries_the_remaining_groups_and_entities(broker):
    q = broker.add_queue("q")
    other = broker.add_queue("o")
    seqs = deferred(q, 4)
    seqs_o = deferred(other, 3)
    ref_o = EntityRef(EntityType.QUEUE, "o", None, None, SubQueue.NONE)
    stats = clocked_stats(broker)
    broker.clock.advance(61)
    c, _ = committer(stats=stats)
    carried = c.commit([*pending_for(Q, seqs), *pending_for(ref_o, seqs_o)])
    assert sum(g.count for e in carried for g in e.groups) == 7 and len(carried) == 2
    assert stats.carried_forward == 7


def test_terminate_in_the_commit_stops_before_the_next_call(broker, monkeypatch):
    q = broker.add_queue("q")
    seqs = deferred(q, 600)
    stats = clocked_stats(broker)
    c, _ = committer(stats=stats)
    after_each_receive(monkeypatch, lambda n: stats.terminate.set() if n == 1 else None)
    assert c.commit(pending_for(Q, seqs)) == []
    assert stats.committed == 250 and stats.carried_forward == 0
    assert len([op for op, _ in broker.calls if op == "receive_deferred_messages"]) == 1


def test_a_retry_wait_that_ends_in_terminate_makes_no_further_call():
    calls = []
    terminated = [False]

    def fn():
        calls.append(1)
        raise ServiceBusServerBusyError(message="busy")

    def sleep(_):
        terminated[0] = True  # SIGTERM woke the wait

    with pytest.raises(RunStopped):
        with_transient_retry(fn, sleep=sleep, terminated=lambda: terminated[0])
    assert len(calls) == 1


def test_the_commit_wakes_from_a_backoff_on_terminate(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 2)
    broker.inject_commit_errors([ServiceBusServerBusyError(message="busy")])
    stats = clocked_stats(broker)
    c = PendingCommitter(connector(), configured=Q, stats=stats, sleep=lambda s: stats.terminate.set())
    assert c.commit(pending_for(Q, seqs)) == []  # no "Could not delete" error: the run is terminating
    assert stats.committed == 0 and len([op for op, _ in broker.calls if op == "receive_deferred_messages"]) == 1


def test_pause_wakes_on_terminate():
    import threading
    import time

    stats = RunStats(mode="complete")
    threading.Timer(0.05, stats.terminate.set).start()
    started = time.monotonic()
    stats.pause(30)
    assert time.monotonic() - started < 5


def test_terminate_during_a_bisect_makes_no_further_request(broker):
    q = broker.add_queue("q")
    seqs = deferred(q, 4)
    stats = RunStats(mode="complete")
    client = connector().commit_client()
    with client.get_queue_receiver(
        "q", receive_mode=ServiceBusReceiveMode.RECEIVE_AND_DELETE, prefetch_count=1, keep_alive=0
    ) as r:
        calls = []
        original = r.receive_deferred_messages

        def first_call_fails_then_terminate(*args, **kwargs):
            calls.append(1)
            stats.terminate.set()  # SIGTERM arrives while the first request (with a missing number) runs
            return original(*args, **kwargs)

        r.receive_deferred_messages = first_call_fails_then_terminate
        with pytest.raises(RunStopped):
            receive_deferred_bisect(r, [seqs[0], 777, seqs[1]], sleep=lambda s: None, terminated=stats.terminate.is_set)
    assert len(calls) == 1  # no split request after the terminate


# --- gone sequence numbers: one peek instead of a bisection (CFTL-1157 part 4) ----------------------


def ops(broker, name):
    return [op for op, _ in broker.calls if op == name]


def gone_in_the_middle(broker, total=250, gone=100):
    """A queue with ``total`` deferred messages of which the first ``gone`` are settled meanwhile (an
    earlier commit that lost its state); returns every number, the stored set of the next run."""
    q = broker.add_queue("q")
    seqs = deferred(q, total)
    first, _ = committer()
    first.commit(pending_for(Q, seqs[:gone]))
    broker.calls.clear()
    return q, seqs


def test_gone_numbers_on_a_plain_entity_cost_one_peek_and_one_more_request(broker):
    q, seqs = gone_in_the_middle(broker)
    c, stats = committer(info=EntityInfo())
    assert c.commit(pending_for(Q, seqs)) == []
    assert stats.committed == 150 and stats.already_gone == 100 and q.sequence_numbers() == []
    assert [op for op, _ in broker.calls] == ["receive_deferred_messages", "peek_messages", "receive_deferred_messages"]
    (peek,) = [details for op, details in broker.receivers[-1].operations if op == "peek_messages"]
    assert peek["sequence_number"] == seqs[0]
    requested = [
        d["sequence_numbers"] for op, d in broker.receivers[-1].operations if op == "receive_deferred_messages"
    ]
    assert requested == [seqs, seqs[100:]]  # the second request holds only what the peek still saw


def test_nothing_gone_stays_one_call_per_chunk(broker):
    q = broker.add_queue("q")
    c, stats = committer(info=EntityInfo())
    c.commit(pending_for(Q, deferred(q, 600)))
    assert len(ops(broker, "receive_deferred_messages")) == 3 and not ops(broker, "peek_messages")
    assert stats.already_gone == 0


def test_everything_gone_needs_no_second_request(broker):
    _, seqs = gone_in_the_middle(broker, total=20, gone=20)
    c, stats = committer(info=EntityInfo())
    c.commit(pending_for(Q, seqs))
    assert stats.already_gone == 20 and stats.committed == 0
    assert len(ops(broker, "receive_deferred_messages")) == 1 and len(ops(broker, "peek_messages")) == 1


def test_the_peek_check_falls_back_to_bisection_when_the_reduced_request_still_fails(broker, monkeypatch):
    q, seqs = gone_in_the_middle(broker, total=8, gone=2)
    # call 1: the whole chunk (real not found); call 2: the reduced request (made to fail once more)
    _fail_deferred_call(monkeypatch, 2, MessageNotFoundError(message="expired between the peek and the request"))
    c, stats = committer(info=EntityInfo())
    c.commit(pending_for(Q, seqs))
    assert stats.committed == 6 and stats.already_gone == 2 and q.sequence_numbers() == []
    assert len(ops(broker, "peek_messages")) == 1 and len(ops(broker, "receive_deferred_messages")) == 3
    # recorded by the broker: the whole chunk, then the two halves (the injected failure never reached it)


def test_a_peek_that_cannot_say_falls_back_to_bisection(broker, monkeypatch):
    q, seqs = gone_in_the_middle(broker, total=5, gone=1)
    monkeypatch.setattr(commit_mod, "ORPHAN_PAGE_SIZE", 2)
    monkeypatch.setattr(commit_mod, "PEEK_CHECK_PAGES", 1)  # two messages seen: not past the last number
    c, stats = committer(info=EntityInfo())
    c.commit(pending_for(Q, seqs))
    assert stats.committed == 4 and stats.already_gone == 1 and q.sequence_numbers() == []
    assert len(ops(broker, "peek_messages")) == 1


def test_a_peek_error_falls_back_to_bisection(broker, monkeypatch):
    q, seqs = gone_in_the_middle(broker, total=5, gone=1)
    broker.inject_peek_error(ServiceBusError("peek refused"), on_call=1)
    c, stats = committer(info=EntityInfo())
    c.commit(pending_for(Q, seqs))
    assert stats.committed == 4 and stats.already_gone == 1 and q.sequence_numbers() == []


def test_partitioned_entities_still_bisect(broker):
    p = broker.add_queue("p", partitioned=True)
    ref = EntityRef(EntityType.QUEUE, "p", None, None, SubQueue.NONE)
    seqs = [p.send(b"x", partition=0) for _ in range(6)]
    for s in seqs:
        p.defer_existing(s)
    c, _ = committer(configured=ref)
    c.commit(pending_for(ref, seqs[:2]))
    broker.calls.clear()
    c, stats = committer(configured=ref, info=EntityInfo(partitioned=True))
    c.commit(pending_for(ref, seqs))
    assert stats.committed == 4 and stats.already_gone == 2 and not ops(broker, "peek_messages")


def test_unknown_partitioning_is_told_by_the_stored_numbers(broker):
    p = broker.add_queue("p", partitioned=True)
    ref = EntityRef(EntityType.QUEUE, "p", None, None, SubQueue.NONE)
    seqs = [p.send(b"x", partition=2) for _ in range(4)]
    for s in seqs:
        p.defer_existing(s)
    c, stats = committer(configured=ref, info=EntityInfo())  # partitioned is None: unknown
    c.commit(pending_for(ref, seqs + [seqs[-1] + 1]))
    assert stats.committed == 4 and stats.already_gone == 1 and not ops(broker, "peek_messages")


def test_sub_queues_and_other_entities_still_bisect(broker):
    s = broker.add_queue("s")
    seq = s.send(b"x")
    s.dead_letter_existing(seq, "r", "d")
    s.dead_letter.defer_existing(seq)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.DEAD_LETTER)
    c, stats = committer(configured=ref, info=EntityInfo())
    c.commit(pending_for(ref, [seq, seq + 5]))
    assert stats.committed == 1 and stats.already_gone == 1 and not ops(broker, "peek_messages")
    q = broker.add_queue("q")
    seqs = deferred(q, 3)
    c, stats = committer(configured=ref, info=EntityInfo())  # `q` is not the configured entity
    c.commit(pending_for(Q, seqs + [seqs[-1] + 1]))
    assert stats.already_gone == 1 and not ops(broker, "peek_messages")


def test_sessions_still_bisect(broker):
    s = broker.add_queue("s", sessions=True)
    ref = EntityRef(EntityType.QUEUE, "s", None, None, SubQueue.NONE)
    seqs = deferred(s, 3, session_id="A")
    c, stats = committer(configured=ref, info=EntityInfo())
    c.commit(pending_for(ref, seqs + [seqs[-1] + 1], session_id="A"))
    assert stats.committed == 3 and stats.already_gone == 1 and not ops(broker, "peek_messages")


def test_terminate_before_the_peek_makes_no_further_request(broker):
    _, seqs = gone_in_the_middle(broker, total=6, gone=2)
    stats = RunStats(mode="complete")
    client = connector().commit_client()
    with client.get_queue_receiver(
        "q", receive_mode=ServiceBusReceiveMode.RECEIVE_AND_DELETE, prefetch_count=1, keep_alive=0
    ) as r:
        stats.terminate.set()
        with pytest.raises(RunStopped):
            commit_mod.receive_deferred_checked(r, seqs, sleep=lambda s: None, terminated=stats.terminate.is_set)
    assert not ops(broker, "peek_messages")


def test_an_empty_range_group_is_a_no_op_with_metadata(broker):
    broker.add_queue("q")
    c, stats = committer(info=EntityInfo())
    state = pending_for(Q, [1])
    state[0].groups[0].ranges = [[10, 5]]  # a hand-edited state: nothing to delete
    assert c.commit(state) == [] and stats.committed == 0 and not broker.calls


def test_a_deadline_during_the_peek_sends_no_reduced_request_and_carries_the_chunk(broker, monkeypatch):
    q, seqs = gone_in_the_middle(broker, total=6, gone=2)
    clock = [0.0]
    stats = RunStats(mode="defer_commit", max_duration_seconds=60.0, monotonic=lambda: clock[0])
    original = commit_mod.peek_present

    def slow_peek(*args, **kwargs):
        result = original(*args, **kwargs)
        clock[0] = 61.0  # Max Duration runs out during the peek
        return result

    monkeypatch.setattr(commit_mod, "peek_present", slow_peek)
    c, _ = committer(info=EntityInfo(), stats=stats)
    (carried,) = c.commit(pending_for(Q, seqs))
    assert len(ops(broker, "receive_deferred_messages")) == 1  # only the whole-chunk request that failed
    assert carried.groups[0].ranges == [[seqs[0], seqs[-1]]] and stats.committed == 0
    assert len(q.sequence_numbers()) == 4


def test_terminate_during_the_peek_sends_no_reduced_request_and_carries_nothing(broker, monkeypatch):
    q, seqs = gone_in_the_middle(broker, total=6, gone=2)
    stats = RunStats(mode="defer_commit")
    original = commit_mod.peek_present

    def terminating_peek(*args, **kwargs):
        result = original(*args, **kwargs)
        stats.terminate.set()
        return result

    monkeypatch.setattr(commit_mod, "peek_present", terminating_peek)
    c, _ = committer(info=EntityInfo(), stats=stats)
    assert c.commit(pending_for(Q, seqs)) == []
    assert len(ops(broker, "receive_deferred_messages")) == 1 and len(q.sequence_numbers()) == 4


def test_unknown_metadata_with_partition_zero_and_other_partitions_bisects_every_group(broker):
    p = broker.add_queue("p", partitioned=True)
    ref = EntityRef(EntityType.QUEUE, "p", None, None, SubQueue.NONE)
    zero = [p.send(b"x", partition=0) for _ in range(4)]
    three = [p.send(b"x", partition=3) for _ in range(2)]
    for s in zero + three:
        p.defer_existing(s)
    c, _ = committer(configured=ref)
    c.commit(pending_for(ref, zero[:1]))
    broker.calls.clear()
    c, stats = committer(configured=ref, info=EntityInfo())  # partitioned is None: unknown
    c.commit(pending_for(ref, zero + three))
    assert stats.committed == 5 and stats.already_gone == 1 and not ops(broker, "peek_messages")


def test_unknown_metadata_with_only_partition_zero_numbers_uses_the_peek_check(broker):
    _, seqs = gone_in_the_middle(broker, total=6, gone=2)
    c, stats = committer(info=EntityInfo())
    c.commit(pending_for(Q, seqs))
    assert stats.already_gone == 2 and len(ops(broker, "peek_messages")) == 1


def test_a_stop_after_the_first_peek_page_sends_no_second_peek_and_no_request(broker, monkeypatch):
    q, seqs = gone_in_the_middle(broker, total=6, gone=1)
    monkeypatch.setattr(commit_mod, "ORPHAN_PAGE_SIZE", 2)  # three pages for the chunk
    stats = RunStats(mode="defer_commit")
    original = FakeReceiver.peek_messages

    def terminating(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        stats.terminate.set()
        return result

    monkeypatch.setattr(FakeReceiver, "peek_messages", terminating)
    c, _ = committer(info=EntityInfo(), stats=stats)
    assert c.commit(pending_for(Q, seqs)) == []
    assert len(ops(broker, "peek_messages")) == 1 and len(ops(broker, "receive_deferred_messages")) == 1
    assert len(q.sequence_numbers()) == 5


def test_a_stop_before_the_first_peek_page_sends_no_peek(broker):
    _, seqs = gone_in_the_middle(broker, total=6, gone=1)
    stats = RunStats(mode="defer_commit")
    stats.terminate.set()
    client = connector().commit_client()
    with (
        client.get_queue_receiver(
            "q", receive_mode=ServiceBusReceiveMode.RECEIVE_AND_DELETE, prefetch_count=1, keep_alive=0
        ) as r,
        pytest.raises(commit_mod._Stopped),
    ):
        commit_mod.peek_present(r, seqs, sleep=lambda s: None, should_stop=stats.terminate.is_set)
    assert not ops(broker, "peek_messages")
