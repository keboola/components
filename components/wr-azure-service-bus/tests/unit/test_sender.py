import threading
from typing import cast

import pytest
from azure.servicebus import ServiceBusMessage, ServiceBusSender
from azure.servicebus.exceptions import (
    MessageSizeExceededError,
    MessagingEntityNotFoundError,
    ServiceBusAuthenticationError,
    ServiceBusConnectionError,
)
from keboola.component.exceptions import UserException

from sender import STOP_POLL_SECONDS, MessageSender, StopFlag, Terminated


def _messages(*bodies: str) -> list[ServiceBusMessage]:
    return [ServiceBusMessage(b) for b in bodies]


class FakeBatch:
    def __init__(self, cap, max_size_in_bytes=262144):
        self.cap, self.msgs = cap, []
        self.max_size_in_bytes = max_size_in_bytes  # read by the sender's safety-margin probe

    def add_message(self, m):
        if len(self.msgs) >= self.cap:
            raise MessageSizeExceededError(message="full")
        self.msgs.append(m)


class FakeSender:
    def __init__(self, cap=2):
        self.cap, self.sent_batches, self.sent_singles = cap, [], []
        self.closed = False
        self.batches_created = 0

    def create_message_batch(self, max_size_in_bytes=None):
        self.batches_created += 1
        return FakeBatch(self.cap)

    def send_messages(self, x, **kwargs):
        if isinstance(x, FakeBatch):
            self.sent_batches.append(list(x.msgs))
        else:
            self.sent_singles.append(x)

    def close(self):
        self.closed = True


def _sender(fake) -> ServiceBusSender:
    return cast(ServiceBusSender, fake)


def test_flush_by_size_overflow():
    fs = FakeSender(cap=2)
    n = MessageSender(_sender(fs), batch_size=1000).send(_messages("a", "b", "c"))  # cap 2 -> 2 batches
    assert n == 3
    assert len(fs.sent_batches) == 2


def test_flush_by_count():
    fs = FakeSender(cap=1000)
    MessageSender(_sender(fs), batch_size=2).send(_messages("a", "b", "c", "d"))
    assert [len(b) for b in fs.sent_batches] == [2, 2]


def test_batches_are_capped_below_link_max_by_safety_margin():
    # The SDK undercounts the batch wire size, so a batch packed to the raw link max
    # encodes over the broker limit. The sender must reserve a margin: probe the link
    # max once (no cap requested), then create real batches at link_max - margin.
    from sender import BATCH_SIZE_SAFETY_MARGIN_BYTES

    link_max = 262144

    class RecordingSender:
        def __init__(self):
            self.requested = []

        def create_message_batch(self, max_size_in_bytes=None):
            self.requested.append(max_size_in_bytes)
            return FakeBatch(cap=1000, max_size_in_bytes=link_max)

        def send_messages(self, x, **kwargs):
            pass

        def close(self):
            pass

    rec = RecordingSender()
    MessageSender(_sender(rec), batch_size=1000).send(_messages("a", "b"))
    assert rec.requested[0] is None  # first call probes the link-negotiated max
    assert rec.requested[1] == link_max - BATCH_SIZE_SAFETY_MARGIN_BYTES  # real batch reserves the margin


def test_single_send_fallback_when_message_overflows_empty_batch():
    fs = FakeSender(cap=0)  # every batch is immediately full -> empty-batch overflow
    msgs = _messages("x", "y")
    n = MessageSender(_sender(fs), batch_size=1000).send(msgs)
    assert n == 2
    assert fs.sent_singles == msgs
    assert fs.sent_batches == []


def test_oversized_message_raises_user_exception():
    class OversizedSender:
        def create_message_batch(self, max_size_in_bytes=None):
            return FakeBatch(cap=0)

        def send_messages(self, x, **kwargs):
            raise MessageSizeExceededError(message="too big")

        def close(self):
            pass

    with pytest.raises(UserException):
        MessageSender(_sender(OversizedSender()), batch_size=1000).send(_messages("huge"))


def test_empty_input_sends_nothing():
    fs = FakeSender(cap=1000)
    n = MessageSender(_sender(fs), batch_size=1000).send([])
    assert n == 0
    assert fs.sent_batches == []
    assert fs.sent_singles == []
    # Empty input must not open the AMQP link: create_message_batch() is the first
    # broker round-trip, so it must not be called when there is nothing to send.
    assert fs.batches_created == 0


def test_close_swallows_error_as_warning():
    class BadCloseSender(FakeSender):
        def close(self):
            raise RuntimeError("connection dropped after delivery")

    # close() must not raise (G4 no double-send)
    MessageSender(_sender(BadCloseSender()), batch_size=1000).close()


class RaisingOnBatchSender:
    def __init__(self, error):
        self.error = error

    def create_message_batch(self, max_size_in_bytes=None):
        raise self.error

    def send_messages(self, x, **kwargs):
        pass

    def close(self):
        pass


class RaisingOnSendSender:
    def __init__(self, error):
        self.error = error

    def create_message_batch(self, max_size_in_bytes=None):
        return FakeBatch(cap=1000)

    def send_messages(self, x, **kwargs):
        raise self.error

    def close(self):
        pass


@pytest.mark.parametrize(
    "error",
    [
        ServiceBusConnectionError(message="namespace unreachable"),
        ServiceBusAuthenticationError(message="bad credentials"),
        MessagingEntityNotFoundError(message="no such queue"),
    ],
)
def test_broker_error_on_create_batch_maps_to_user_exception(error):
    # A broker error is user-fixable -> UserException, not a bare ServiceBusError (which would exit 2).
    with pytest.raises(UserException):
        MessageSender(_sender(RaisingOnBatchSender(error)), batch_size=1000, entity_name="q1").send(_messages("a"))


def test_broker_error_on_flush_maps_to_user_exception():
    sender = RaisingOnSendSender(ServiceBusConnectionError(message="namespace unreachable"))
    with pytest.raises(UserException):
        # batch_size=1 forces a flush (send_messages) on the second message.
        MessageSender(_sender(sender), batch_size=1, entity_name="q1").send(_messages("a", "b"))


def test_sent_count_reflects_partial_delivery_before_failure():
    # I6: sent_count exposes how many messages were confirmed delivered before a mid-run flush failed.
    class PartialSender:
        def __init__(self):
            self.calls = 0

        def create_message_batch(self, max_size_in_bytes=None):
            return FakeBatch(cap=1000)

        def send_messages(self, x, **kwargs):
            self.calls += 1
            if self.calls == 2:
                raise ServiceBusConnectionError(message="dropped")

        def close(self):
            pass

    sender = MessageSender(_sender(PartialSender()), batch_size=1, entity_name="q1")
    with pytest.raises(UserException):
        sender.send(_messages("a", "b", "c"))
    assert sender.sent_count == 1  # first single-message batch flushed before the 2nd flush failed


def test_broker_error_message_redacts_sas_key():
    error = ServiceBusConnectionError(message="failed Endpoint=sb://x/;SharedAccessKey=SECRETKEY end")
    with pytest.raises(UserException) as exc:
        MessageSender(_sender(RaisingOnBatchSender(error)), batch_size=1000, entity_name="q1").send(_messages("a"))
    assert "SECRETKEY" not in str(exc.value)
    assert "SharedAccessKey=***" in str(exc.value)


class FakeClock:
    """A clock that the pacing sleep advances; it never really sleeps."""

    def __init__(self):
        self.now = 0.0
        self.waited = 0.0
        self.stopped = False
        self.on_sleep = None

    def __call__(self):
        return self.now

    def is_set(self):
        return self.stopped

    def sleep(self, delay):
        self.waited += delay
        self.now += delay
        if self.on_sleep:
            self.on_sleep()


def _paced(fs, clock, batch_size, max_rate):
    return MessageSender(
        _sender(fs),
        batch_size=batch_size,
        stop=cast(threading.Event, clock),
        max_rate=max_rate,
        clock=clock,
        sleep=clock.sleep,
    )


def test_pacing_sends_evenly_at_the_limit():
    fs, clock = FakeSender(cap=1000), FakeClock()
    n = _paced(fs, clock, batch_size=1000, max_rate=100).send(_messages(*[str(i) for i in range(1000)]))
    assert n == 1000
    assert [len(b) for b in fs.sent_batches] == [100] * 10
    assert clock.waited == pytest.approx(9.0)  # the last send is not followed by a wait


def test_batch_is_capped_to_the_limit():
    fs, clock = FakeSender(cap=1000), FakeClock()
    _paced(fs, clock, batch_size=1000, max_rate=3).send(_messages(*"abcdefg"))
    assert [len(b) for b in fs.sent_batches] == [3, 3, 1]


def test_limit_above_batch_size_keeps_batch_size():
    fs, clock = FakeSender(cap=1000), FakeClock()
    _paced(fs, clock, batch_size=2, max_rate=100).send(_messages(*"abcd"))
    assert [len(b) for b in fs.sent_batches] == [2, 2]


def test_limit_zero_keeps_batching_and_never_waits():
    fs, clock = FakeSender(cap=1000), FakeClock()
    _paced(fs, clock, batch_size=2, max_rate=0).send(_messages(*"abcde"))
    assert [len(b) for b in fs.sent_batches] == [2, 2, 1]
    assert clock.waited == 0


def test_terminate_during_the_pacing_wait_sends_nothing_more():
    fs, clock = FakeSender(cap=1000), FakeClock()
    clock.on_sleep = lambda: setattr(clock, "stopped", True)
    sender = _paced(fs, clock, batch_size=2, max_rate=2)
    with pytest.raises(Terminated) as err:
        sender.send(_messages(*"abcdef"))
    assert err.value.sent_count == 2 == sender.sent_count
    assert len(fs.sent_batches) == 1
    assert clock.waited <= STOP_POLL_SECONDS  # woke within one slice


def test_stop_flag_takes_no_lock():
    flag = StopFlag()
    assert not flag.is_set()
    flag.set()
    assert flag.is_set()
    assert not [v for v in vars(flag).values() if hasattr(v, "acquire")]  # no Event/Condition/Lock inside


def test_real_sigterm_during_a_paced_wait_raises_terminated():
    import os
    import signal

    fs = FakeSender(cap=1000)
    flag = StopFlag()
    previous = signal.signal(signal.SIGTERM, lambda _s, _f: flag.set())
    try:
        sender = MessageSender(_sender(fs), batch_size=2, stop=flag, max_rate=2)  # 1 s between sends

        def messages():
            yield from _messages("a", "b")
            threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
            yield from _messages("c", "d")

        with pytest.raises(Terminated) as err:
            sender.send(messages())
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert err.value.sent_count == 2 == sender.sent_count
    assert len(fs.sent_batches) == 1


def test_send_timeout_equals_back_off_budget_of_the_sdk():
    from azure.core.pipeline.policies import RetryMode
    from azure.servicebus._base_handler import _get_backoff_time

    from sender import SEND_ATTEMPTS_SECONDS, SEND_RETRY, SEND_TIMEOUT_SECONDS

    # _base_handler._backoff calls it with retried_times = 1..retry_total
    backoff = sum(
        _get_backoff_time(
            RetryMode(SEND_RETRY["retry_mode"]),
            SEND_RETRY["retry_backoff_factor"],
            SEND_RETRY["retry_backoff_max"],
            n,
        )
        for n in range(1, SEND_RETRY["retry_total"] + 1)
    )
    assert backoff == 90
    assert backoff + SEND_ATTEMPTS_SECONDS == SEND_TIMEOUT_SECONDS == 150
