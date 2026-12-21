import logging
import os
import signal
import threading
from typing import cast
from unittest import mock

import pytest
from azure.servicebus import ServiceBusMessage, ServiceBusSender
from keboola.component.exceptions import UserException

import component as component_mod
import progress
from component import Component
from progress import SDK_COUNTER, Ticker, configure_logging, format_summary
from sender import MessageSender, Terminated

from .test_component import BASE_PARAMS, FakeClient, FakeSender, _write_datadir
from .test_sender import FakeSender as BatchingFakeSender

RETRY_LINE = "%r has an exception (%r). Retrying..."
BUSY_LINE = "AMQP error occurred: (%r), condition: (%r), description: (%r)."


@pytest.fixture
def restore_azure_loggers():
    saved = {
        name: (logging.getLogger(name).level, logging.getLogger(name).propagate, list(logging.getLogger(name).handlers))
        for name in ("azure", "azure.servicebus")
    }
    yield
    for name, (level, propagate, handlers) in saved.items():
        lg = logging.getLogger(name)
        lg.setLevel(level)
        lg.propagate = propagate
        lg.handlers[:] = handlers


@pytest.mark.parametrize("debug", [False, True])
def test_sdk_lines_are_counted_and_hidden_unless_debug(restore_azure_loggers, debug):
    root = logging.getLogger()
    seen: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: seen.append(record.getMessage())  # ty: ignore[invalid-assignment]
    root.addHandler(handler)
    try:
        configure_logging(debug)
        sdk = logging.getLogger("azure.servicebus._base_handler")
        sdk.info(BUSY_LINE, None, b"com.microsoft:server-busy", "throttled")
        sdk.info(BUSY_LINE, None, b"amqp:link:detach-forced", "detached")
        sdk.info(RETRY_LINE, "sender", "ServiceBusServerBusyError('server-busy')")
        sdk.info("Link state changed")
        assert SDK_COUNTER.throttled == 1
        assert SDK_COUNTER.retries == 1
        assert bool([m for m in seen if "Retrying" in m or "server-busy" in m]) is debug
        configure_logging(debug)
        assert (SDK_COUNTER.throttled, SDK_COUNTER.retries) == (0, 0)
        servicebus = logging.getLogger("azure.servicebus")
        assert sum(isinstance(h, progress.SdkCounter) for h in servicebus.handlers) == 1
    finally:
        root.removeHandler(handler)


class StopAfterFirstSend(BatchingFakeSender):
    """Sets the stop event while its first send is in flight; that send still completes."""

    def __init__(self, stop, cap):
        super().__init__(cap=cap)
        self.stop = stop

    def send_messages(self, x, **kwargs):
        super().send_messages(x, **kwargs)
        self.stop.set()


def test_stop_event_sends_nothing_more_and_counts_exactly():
    stop = threading.Event()
    fake = StopAfterFirstSend(stop, cap=1000)
    sender = MessageSender(cast(ServiceBusSender, fake), batch_size=2, entity_name="q", stop=stop)
    messages = [ServiceBusMessage(str(i)) for i in range(7)]
    with pytest.raises(Terminated) as err:
        sender.send(messages)
    assert err.value.sent_count == 2 == sender.sent_count
    assert sender.batches == 1
    assert len(fake.sent_batches) == 1  # the in-flight batch finished, the filled next one was not sent


def test_filled_but_unsent_batch_is_not_sent_after_stop():
    stop = threading.Event()
    fake = BatchingFakeSender(cap=1000)
    sender = MessageSender(cast(ServiceBusSender, fake), batch_size=10, entity_name="q", stop=stop)

    def messages():
        yield ServiceBusMessage("a")
        yield ServiceBusMessage("b")
        stop.set()  # input ends with a filled batch of 2 not yet sent

    with pytest.raises(Terminated):
        sender.send(messages())
    assert fake.sent_batches == [] and fake.sent_singles == []
    assert sender.sent_count == 0


def _ticker(sent, stop=None, interval=60):
    clock = {"now": 1000.0}
    stats = mock.Mock(sent_count=sent, batches=3, first_send_at=1000.0, last_sent_at=1010.0)
    ticker = Ticker(stats, stop or threading.Event(), interval=interval, clock=lambda: clock["now"])
    return ticker, stats, clock


def test_ticker_logs_one_progress_line_per_interval(caplog, restore_azure_loggers):
    configure_logging(False)
    SDK_COUNTER.retries, SDK_COUNTER.throttled = 3, 2
    ticker, stats, clock = _ticker(0)
    with caplog.at_level(logging.INFO, logger="progress"):
        clock["now"] = 1030.0
        ticker.tick()
        assert caplog.messages == []  # under the interval: nothing
        stats.sent_count = 60000
        clock["now"] = 1060.0
        ticker.tick()
    assert caplog.messages == [
        (
            "Progress: sent 60000 message(s) in 3 batch(es), 1000 msg/s (last 60 s), 1000 msg/s overall, "
            "SDK retries 3, throttled 2, elapsed 60 s."
        )
    ]


def test_ticker_logs_terminate_line_once_without_waiting_for_interval(caplog):
    stop = threading.Event()
    ticker, _, _ = _ticker(1200, stop)
    with caplog.at_level(logging.INFO, logger="progress"):
        ticker.tick()
        assert caplog.messages == []
        stop.set()
        ticker.tick()
        ticker.tick()
        ticker.close()
    assert caplog.messages == ["terminate received, 1200 confirmed so far, stopping after the send in flight"]


def test_ticker_thread_stops_on_close():
    ticker = Ticker(mock.Mock(sent_count=0), threading.Event(), poll=0.01)
    ticker.start()
    ticker.close()
    assert not ticker._thread.is_alive()


def test_format_summary():
    stats = mock.Mock(sent_count=500, batches=5, first_send_at=10.0, last_sent_at=20.0)
    SDK_COUNTER.retries, SDK_COUNTER.throttled = 1, 0
    assert format_summary(stats) == "5 batch(es), 10 s sending, 50 msg/s, SDK retries 1, throttled 0"


class SigtermSender(FakeSender):
    """Sends one message, then the real SIGTERM handler installed by run() is triggered."""

    def send_messages(self, x, **kwargs):
        super().send_messages(x, **kwargs)
        os.kill(os.getpid(), signal.SIGTERM)


def test_run_terminate_reports_count_exits_via_user_exception_and_restores_handler(tmp_path, caplog):
    rows = [{"a": str(i), "b": "x"} for i in range(5)]
    _write_datadir(tmp_path, {**BASE_PARAMS, "batch_size": 2}, rows)
    client = FakeClient(SigtermSender())
    before = signal.getsignal(signal.SIGTERM)
    with (
        mock.patch.dict(os.environ, {"KBC_DATADIR": str(tmp_path)}),
        mock.patch.object(component_mod, "build_service_bus_client", return_value=client),
        caplog.at_level(logging.INFO),
        pytest.raises(UserException) as err,
    ):
        Component().run()
    assert signal.getsignal(signal.SIGTERM) is before
    assert "2 message(s) were confirmed delivered" in str(err.value)
    assert "duplicate detection" in str(err.value)
    assert len(client.sender.sent) == 2
    assert client.sender.closed
    assert not any("Send failed" in m for m in caplog.messages)


def test_run_success_logs_count_and_summary(tmp_path, caplog):
    _write_datadir(tmp_path, BASE_PARAMS, [{"a": "1", "b": "x"}, {"a": "2", "b": "y"}])
    with (
        mock.patch.dict(os.environ, {"KBC_DATADIR": str(tmp_path)}),
        mock.patch.object(component_mod, "build_service_bus_client", return_value=FakeClient()),
        caplog.at_level(logging.INFO),
    ):
        Component().run()
    assert any(m.startswith("Sent 2 message(s)") for m in caplog.messages)
    assert any(m.startswith("Send summary: 1 batch(es)") for m in caplog.messages)
