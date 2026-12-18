"""The stop drain writes the messages already ordered from the broker and orders no further one (C8).

The fake broker models the SDK prefetch: link credit prefetch_count + 1, a flow for more only when a
receive needs messages and the credit is spent, ordered messages locked at once. A drain that asks for
more than is outstanding therefore locks messages it never reads."""

import logging

import pytest
from keboola.component.exceptions import UserException

from configuration import UnreadablePolicy
from receiver import StopReason, outstanding_count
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
    # credit 51, 3 messages sent: 2 queued + 48 credit are outstanding; the second receive is empty
    assert receives_of(broker) == [1, 50, 48] and len(sink.rows) == 3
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
        assert outstanding_count(opened) == 0
        opened.receive_messages(max_message_count=1, max_wait_time=1)
        assert outstanding_count(opened) == 5  # credit 6, one received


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
