"""The stop drain writes the messages already ordered from the broker and orders no further one (C8).

The fake broker models the SDK prefetch: link credit prefetch_count + 1, a flow for more only when a
receive needs messages and the credit is spent, ordered messages locked at once. A drain that asks for
more than is outstanding therefore locks messages it never reads."""

import logging

import pytest
from azure.servicebus.exceptions import ServiceBusError
from keboola.component.exceptions import UserException

from configuration import UnreadablePolicy
from receiver import StopReason, next_drain_ask
from state import PendingEntity, PendingGroup
from tests.fakes.broker import FakeReceiver
from tests.unit.test_receive_loop import build

MODES = ["complete", "defer_commit"]
LOCK_SECONDS = 300


def source(mode, **extra):
    return {"entity_type": "queue", "queue_name": "q", "settlement_mode": mode, **extra}


def send_many(q, count, **kwargs):
    return [q.send(f"m{i}".encode(), **kwargs) for i in range(count)]


def settled(stats, mode):
    return stats.completed if mode == "complete" else stats.deferred


def receives_of(broker):
    return [d["max_message_count"] for r in broker.receivers for op, d in r.operations if op == "receive_messages"]


def assert_nothing_stranded(broker, q, unread):
    """Nothing is locked, even once every lock would have lapsed, and the unread messages were never
    delivered: no delivery count spent, nothing dead-lettered."""
    assert q.locked_sequence_numbers() == []
    broker.clock.advance(LOCK_SECONDS * 2)
    assert q.dead_letter.sequence_numbers() == []
    assert [q.delivery_count(seq) for seq in unread] == [0] * len(unread)


@pytest.mark.parametrize("mode", MODES)
def test_max_messages_stop_writes_and_settles_what_was_received(broker, mode, caplog):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    seqs = send_many(q, 10)
    loop, sink, stats, _ = build(broker, source=source(mode), limits={"max_messages": 3}, advanced={"batch_size": 3})
    with caplog.at_level(logging.INFO):
        assert loop.run() is StopReason.MAX_MESSAGES
    # prefetch is capped at 3 (credit 4): the fourth was already received, so it is written too
    assert [r["body"] for r in sink.rows] == ["m0", "m1", "m2", "m3"]
    assert stats.received == stats.written == settled(stats, mode) == 4
    assert receives_of(broker) == [3, 1]  # the drain asks for the outstanding one, no more
    assert "Wrote 1 message(s) that were already received when the run stopped." in caplog.text
    assert_nothing_stranded(broker, q, seqs[4:])


@pytest.mark.parametrize("mode", MODES)
def test_watermark_stop_writes_everything_already_received(broker, mode):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    old = send_many(q, 2)
    broker.clock.advance(10)
    t0 = broker.clock.now()
    new = send_many(q, 100)
    loop, sink, stats, _ = build(broker, source=source(mode), advanced={"batch_size": 2}, t0=t0)
    assert loop.run() is StopReason.WATERMARK
    # credit 51 was sent on the first receive: 2 + 2 in the batches, 47 behind them are written by the drain
    assert len(sink.rows) == 51 and stats.received == stats.written == settled(stats, mode) == 51
    assert receives_of(broker) == [2, 2, 47]
    assert_nothing_stranded(broker, q, (old + new)[51:])


@pytest.mark.parametrize("mode", MODES)
def test_max_duration_stop_writes_everything_already_received(broker, mode):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    seqs = send_many(q, 120)
    loop, sink, stats, _ = build(broker, source=source(mode), advanced={"max_duration_seconds": 60, "batch_size": 1})
    original = loop.processor.process
    slowed = []

    def slow(*args, **kwargs):
        if not slowed:
            slowed.append(True)
            broker.clock.advance(61)
        return original(*args, **kwargs)

    loop.processor.process = slow
    assert loop.run() is StopReason.MAX_DURATION
    assert len(sink.rows) == 51 and settled(stats, mode) == 51
    assert_nothing_stranded(broker, q, seqs[51:])


def test_state_budget_stop_defers_what_was_already_received(broker, monkeypatch):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    seqs = send_many(q, 120)
    monkeypatch.setattr("receiver.STATE_BUDGET_BYTES", 1)
    written = []
    loop, sink, stats, _ = build(
        broker,
        source=source("defer_commit"),
        state_size=lambda: len(written) and 1,
        advanced={"batch_size": 1},
    )
    original = sink.write_rows
    sink.write_rows = lambda rows: (written.append(1), original(rows))[1]  # the state grows with the first row
    assert loop.run() is StopReason.STATE_BUDGET
    assert len(sink.rows) == 51 and stats.deferred == 51
    assert_nothing_stranded(broker, q, seqs[51:])


@pytest.mark.parametrize("mode", MODES)
def test_the_drain_orders_no_message_when_the_last_receive_used_all_credit(broker, mode):
    # prefetch 2 = credit 3 = the batch: after two receives the credit is spent and nothing is outstanding
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    seqs = send_many(q, 10)
    loop, sink, _, _ = build(
        broker,
        source=source(mode),
        limits={"max_messages": 6},
        advanced={"batch_size": 3, "prefetch_count": 2},
    )
    assert loop.run() is StopReason.MAX_MESSAGES
    assert receives_of(broker) == [3, 3] and len(sink.rows) == 6
    assert_nothing_stranded(broker, q, seqs[6:])


def test_a_short_receive_leaves_credit_and_the_drain_ends_on_an_empty_receive(broker):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    send_many(q, 3)
    loop, sink, _, _ = build(broker, advanced={"max_duration_seconds": 60, "batch_size": 1})
    original = loop.processor.process
    slowed = []

    def slow(*args, **kwargs):
        if not slowed:
            slowed.append(True)
            broker.clock.advance(61)
        return original(*args, **kwargs)

    loop.processor.process = slow
    assert loop.run() is StopReason.MAX_DURATION
    # credit 51, 3 messages sent: 2 queued, then the 48 credit left; that receive is empty
    assert receives_of(broker) == [1, 2, 48] and len(sink.rows) == 3
    assert q.sequence_numbers() == [] and q.locked_sequence_numbers() == []


def test_batch_smaller_than_prefetch_is_written_at_the_stop(broker):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    seqs = send_many(q, 200)
    loop, sink, _, _ = build(broker, limits={"max_messages": 10}, advanced={"batch_size": 5, "prefetch_count": 40})
    assert loop.run() is StopReason.MAX_MESSAGES
    assert len(sink.rows) == 11  # prefetch is capped at max_messages: credit 11
    assert_nothing_stranded(broker, q, seqs[11:])


def test_a_receiver_that_never_received_has_nothing_outstanding(broker):
    broker.add_queue("q").send(b"a")
    loop, _, _, _ = build(broker)
    with (
        loop._connector.receive_client() as client,
        loop._entity.open_receiver(client, row_key=False, prefetch_count=5) as opened,
    ):
        assert next_drain_ask(opened) == 0
        opened.receive_messages(max_message_count=1, max_wait_time=1)
        assert next_drain_ask(opened) == 5  # credit 6, one received


@pytest.mark.parametrize("mode", MODES)
def test_failing_drain_abandons_and_orders_no_more(broker, mode):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=10)
    seqs = send_many(q, 100)
    broker.inject_body_error(seqs[0], times=5)
    loop, sink, stats, _ = build(broker, source=source(mode), advanced={"batch_size": 1})
    loop.processor.unreadable.policy = UnreadablePolicy.FAIL
    stats.unreadable_recycles = 50
    with pytest.raises(UserException, match="unreadable"):
        loop.run()
    assert sink.rows == []
    assert receives_of(broker) == [1, 50]  # the credit 51 was granted at the first receive: 1 + 50 outstanding
    assert q.locked_sequence_numbers() == [seqs[0]]  # the failing message itself: the fail policy leaves it
    assert [q.delivery_count(s) for s in seqs[1:51]] == [1] * 50  # the abandoned 50
    assert [q.delivery_count(s) for s in seqs[51:]] == [0] * 49


@pytest.mark.parametrize("mode", MODES)
def test_terminate_does_no_drain_and_leaves_buffered_messages_locked(broker, mode):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS)
    seqs = send_many(q, 100)
    loop, sink, stats, _ = build(broker, source=source(mode), advanced={"batch_size": 1})
    original = loop.processor.process

    def terminate_after(*args, **kwargs):
        result = original(*args, **kwargs)
        stats.terminate.set()
        return result

    loop.processor.process = terminate_after
    assert loop.run() is StopReason.TERMINATED
    assert receives_of(broker) == [1] and len(sink.rows) == 1
    assert not any(op == "abandon_message" for r in broker.receivers for op, _ in r.operations)
    assert q.locked_sequence_numbers() == seqs[1:51]  # they wait for their lock to expire


def test_unreadable_body_in_the_drained_batch_follows_the_policy(broker):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS)
    seqs = send_many(q, 5)
    broker.inject_body_error(seqs[1], times=5)
    loop, sink, stats, _ = build(broker, limits={"max_messages": 1}, advanced={"batch_size": 1})
    stats.unreadable_recycles = 50  # no retry
    assert loop.run() is StopReason.MAX_MESSAGES
    assert [r["body"] for r in sink.rows] == ["m0"]
    assert q.dead_letter.sequence_numbers() == [seqs[1]]  # the default policy: dead-letter
    assert q.sequence_numbers() == seqs[2:]


def test_unreadable_body_in_the_drained_batch_fails_the_run_when_the_policy_says_so(broker):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS)
    seqs = send_many(q, 5)
    broker.inject_body_error(seqs[1], times=5)
    loop, sink, stats, _ = build(broker, limits={"max_messages": 1}, advanced={"batch_size": 1})
    loop.processor.unreadable.policy = UnreadablePolicy.FAIL
    stats.unreadable_recycles = 50
    with pytest.raises(UserException, match="unreadable"):
        loop.run()
    assert [r["body"] for r in sink.rows] == ["m0"] and stats.completed == 1
    assert q.locked_sequence_numbers() == [seqs[1]]  # the unreadable one: the fail policy leaves it
    assert q.sequence_numbers() == seqs[1:]


def test_receive_and_delete_writes_what_was_received_and_deletes_no_more(broker):
    q = broker.add_queue("q")
    seqs = send_many(q, 6)
    loop, sink, stats, _ = build(
        broker, source=source("receive_and_delete"), limits={"max_messages": 1}, advanced={"batch_size": 1}
    )
    assert loop.run() is StopReason.MAX_MESSAGES
    assert [r["body"] for r in sink.rows] == ["m0", "m1"]  # prefetch 1: credit 2
    assert q.sequence_numbers() == seqs[2:] and stats.deleted_on_receive == 2


def test_session_watermark_stop_writes_the_session_and_leaves_the_rest_unread(broker):
    s = broker.add_queue("s", sessions=True, lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    t0 = broker.clock.now()
    seqs = [s.send(f"a{i}".encode(), session_id="A") for i in range(60)]
    loop, sink, stats, _ = build(
        broker,
        source={"entity_type": "queue", "queue_name": "s", "session_enabled": True},
        advanced={"batch_size": 1},
        t0=t0,
    )
    assert loop.run() is StopReason.SESSION_REVISITED
    assert len(sink.rows) == 51 and stats.completed == 51  # the batch of 1 and the 50 already received
    assert s.sequence_numbers() == seqs[51:] and s.locked_sequence_numbers() == []
    assert [s.delivery_count(x) for x in seqs[51:]] == [0] * 9


# --- partial arrival: queued messages and unused credit at the same time ----------------------------------


def slow_first_batch(loop, broker, seconds=61):
    """The first batch takes ``seconds`` of fake time: the run then stops at Max Duration."""
    original = loop.processor.process
    slowed = []

    def slow(*args, **kwargs):
        if not slowed:
            slowed.append(True)
            broker.clock.advance(seconds)
        return original(*args, **kwargs)

    loop.processor.process = slow


def partial_arrival_run(broker, mode="complete", **kwargs):
    """Prefetch 10 (credit 11), the broker sends 3 per step: the first receive leaves 2 queued and 8 credit."""
    broker.arrival_per_step = 3
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    seqs = send_many(q, 100)
    loop, sink, stats, pending = build(
        broker, source=source(mode), advanced={"max_duration_seconds": 60, "batch_size": 1, "prefetch_count": 10}
    )
    slow_first_batch(loop, broker)
    return q, seqs, loop, sink, stats, pending


@pytest.mark.parametrize("mode", MODES)
def test_queued_messages_and_unused_credit_are_drained_without_a_new_flow(broker, mode):
    q, seqs, loop, sink, stats, _ = partial_arrival_run(broker, mode)
    assert loop.run() is StopReason.MAX_DURATION
    assert receives_of(broker) == [1, 2, 8]  # the queue first (returns at once), then the credit
    assert [r.flows for r in broker.receivers if r.operations and r.operations[0][0] == "receive_messages"] == [[11]]
    assert len(sink.rows) == 11 and settled(stats, mode) == 11
    assert_nothing_stranded(broker, q, seqs[11:])


@pytest.mark.parametrize("mode", MODES)
def test_a_later_pass_failing_keeps_what_the_earlier_pass_wrote(broker, mode, caplog):
    _, _, loop, sink, stats, _ = partial_arrival_run(broker, mode)
    broker.single_step_receives = True
    broker.inject_receive_error(ServiceBusError(message="link detached"), on_call=3)  # the drain's second pass
    with caplog.at_level(logging.INFO):
        assert loop.run() is StopReason.MAX_DURATION
    assert len(sink.rows) == 3 and settled(stats, mode) == 3  # the batch and the first pass (2 queued)
    assert "Wrote 2 message(s) that were already received when the run stopped." in caplog.text
    assert "The stop drain failed" in caplog.text and "primary key removes the duplicates" in caplog.text
    assert stats.recoveries == 0


@pytest.mark.parametrize("mode", MODES)
def test_terminate_during_the_receive_phase_settles_nothing(broker, monkeypatch, mode):
    _, _, loop, sink, stats, _ = partial_arrival_run(broker, mode)
    original = FakeReceiver.receive_messages
    calls = []

    def terminate_after_the_first_pass(self, *args, **kwargs):
        batch = original(self, *args, **kwargs)
        calls.append(1)
        if len(calls) == 2:  # the first drain pass
            stats.terminate.set()
        return batch

    monkeypatch.setattr(FakeReceiver, "receive_messages", terminate_after_the_first_pass)
    loop.run()
    assert receives_of(broker) == [1, 2] and len(sink.rows) == 1 and settled(stats, mode) == 1


@pytest.mark.parametrize("mode", MODES)
def test_the_drain_is_bounded_by_the_credit_on_a_queue_that_keeps_filling(broker, mode):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=1)
    send_many(q, 1000)
    loop, sink, _, _ = build(
        broker, source=source(mode), advanced={"max_duration_seconds": 60, "batch_size": 1, "prefetch_count": 10}
    )
    slow_first_batch(loop, broker)
    original_receive = FakeReceiver.receive_messages

    def refill(self, *args, **kwargs):
        q.send(b"late")  # new messages keep arriving while the run drains
        return original_receive(self, *args, **kwargs)

    FakeReceiver.receive_messages = refill
    try:
        assert loop.run() is StopReason.MAX_DURATION
    finally:
        FakeReceiver.receive_messages = original_receive
    assert len(sink.rows) == 11  # the batch and prefetch + 1 - 1: never more than the one flow ordered
    assert [r.flows for r in broker.receivers if r.flows] == [[11]]
    assert q.locked_sequence_numbers() == []
    assert receives_of(broker) == [1, 10]  # the queue of the first receive, nothing else


# --- an error while settling a drained message ------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "method"), [("complete", "complete_message"), ("defer_commit", "defer_message")], ids=MODES
)
def test_a_settle_error_in_the_drain_keeps_the_rows_and_the_next_run_gets_the_message(
    broker, monkeypatch, caplog, mode, method
):
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS)
    seqs = send_many(q, 5)
    loop, sink, stats, pending = build(
        broker, source=source(mode), limits={"max_messages": 1}, advanced={"batch_size": 1}
    )
    original = getattr(FakeReceiver, method)
    calls = []

    def fail_from_the_second(self, message, *args, **kwargs):
        calls.append(message.sequence_number)
        if len(calls) > 1:
            raise ServiceBusError(message="link detached")
        return original(self, message, *args, **kwargs)

    monkeypatch.setattr(FakeReceiver, method, fail_from_the_second)
    with caplog.at_level(logging.WARNING):
        assert loop.run() is StopReason.MAX_MESSAGES
    # prefetch 1 (credit 2): the batch (seq 1) and the drained seq 2, written first; only seq 1 was settled
    assert [r["sequence_number"] for r in sink.rows] == [str(seqs[0]), str(seqs[1])]
    assert settled(stats, mode) == 1 and stats.recoveries == 0
    if mode == "defer_commit":
        assert pending.count == 1  # a deferral enters the pending set only after the broker call returned
    assert "primary key removes the duplicates" in caplog.text
    monkeypatch.setattr(FakeReceiver, method, original)
    broker.clock.advance(LOCK_SECONDS + 1)
    assert q.locked_sequence_numbers() == []
    assert q.delivery_count(seqs[1]) == 1  # redelivered once its lock lapsed: the next run gets it again
    next_loop, next_sink, _, _ = build(broker, source=source(mode), advanced={"batch_size": 100})
    next_loop.run()
    assert str(seqs[1]) in [r["sequence_number"] for r in next_sink.rows]


# --- the drain handles its messages once, after the last receive ---------------------------------------------


def small_queue_run(broker, *, unreadable_seq_index=None, fail_policy=False, messages=5):
    """Prefetch 10 (credit 11), 3 messages per step, a nearly empty queue and max delivery count 3."""
    broker.arrival_per_step = 3
    q = broker.add_queue("q", lock_seconds=LOCK_SECONDS, max_delivery_count=3)
    seqs = send_many(q, messages)
    if unreadable_seq_index is not None:
        broker.inject_body_error(seqs[unreadable_seq_index], times=10)
    loop, sink, stats, _ = build(broker, advanced={"max_duration_seconds": 60, "batch_size": 1, "prefetch_count": 10})
    if fail_policy:
        loop.processor.unreadable.policy = UnreadablePolicy.FAIL
        stats.unreadable_recycles = 50
    return q, seqs, loop, sink, stats


def test_a_failing_run_abandons_each_drained_message_once(broker):
    # seq 1 fails the run; the drain receives seqs 2..5 over two passes. Abandoned after the first pass they
    # would be handed out again on the same link (credit open) and abandoned again until max delivery count.
    q, seqs, loop, _, _ = small_queue_run(broker, unreadable_seq_index=0, fail_policy=True)
    with pytest.raises(UserException, match="unreadable"):
        loop.run()
    assert [q.delivery_count(s) for s in seqs[1:]] == [1] * 4
    assert q.dead_letter.sequence_numbers() == [] and q.locked_sequence_numbers() == [seqs[0]]


def test_the_first_failure_retry_abandon_in_a_normal_drain_happens_once(broker):
    # seq 2 is the first message of the drain and unreadable: abandoned once for a retry on a fresh connection.
    # Handled after pass 1 it would come back in pass 2, fail again, and be dead-lettered instead of retried.
    q, seqs, loop, sink, stats = small_queue_run(broker, unreadable_seq_index=1)
    slow_first_batch(loop, broker)
    assert loop.run() is StopReason.MAX_DURATION
    assert q.delivery_count(seqs[1]) == 1 and q.dead_letter.sequence_numbers() == []
    assert stats.unreadable_recycles == 0 and len(sink.rows) == 4  # seq 1, 3, 4, 5; seq 2 is left to the retry


def test_receive_and_delete_writes_the_second_pass_when_the_first_has_an_unreadable_body(broker):
    broker.arrival_per_step = 2
    q = broker.add_queue("q")
    seqs = send_many(q, 20)
    broker.inject_body_error(seqs[1], times=10)
    loop, sink, stats, _ = build(
        broker,
        source=source("receive_and_delete"),
        advanced={"max_duration_seconds": 60, "batch_size": 1},
    )
    # the configuration refuses prefetch above 1 for this mode; the drain logic is checked with credit 6
    loop._config.advanced.prefetch_count = 5
    loop.processor.unreadable.policy = UnreadablePolicy.FAIL
    stats.unreadable_recycles = 50
    slow_first_batch(loop, broker)
    with pytest.raises(UserException, match="unreadable"):
        loop.run()
    # the batch (seq 1); pass 1 = the queued seq 2 (unreadable); pass 2 = seqs 3-6, already deleted: written
    assert [r["sequence_number"] for r in sink.rows] == [str(seqs[0]), *(str(s) for s in seqs[2:6])]
    assert q.sequence_numbers() == seqs[6:]


@pytest.mark.parametrize("mode", MODES)
def test_max_duration_with_received_messages_writes_them_and_keeps_the_carried_remainder(broker, mode):
    # The deadline has passed when the drain runs (the first batch took 61 s): only terminate stops a drain.
    q, seqs, loop, sink, stats, pending = partial_arrival_run(broker, mode)
    if mode == "defer_commit":  # what a commit cut short by Max Duration carried into this run's pending set
        carried = PendingEntity(
            entity=loop._entity.to_dict(), groups=[PendingGroup(max_body_bytes=9, ranges=[[500, 502]])]
        )
        pending.carry([carried])
    assert loop.run() is StopReason.MAX_DURATION
    assert stats.deadline_reached() and len(sink.rows) == 11 and settled(stats, mode) == 11
    if mode == "defer_commit":
        (group,) = pending.build("t")[0].groups
        assert group.ranges == [[seqs[0], seqs[10]], [500, 502]] and pending.count == 11 + 3
    assert_nothing_stranded(broker, q, seqs[11:])
