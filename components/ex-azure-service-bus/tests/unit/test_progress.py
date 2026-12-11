import logging
import os
import signal
import threading
import time

from progress import ProgressTicker, install_sigterm
from stats import RunStats


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def ticker_for(stats, clock, **kw):
    return ProgressTicker(stats, interval=60, monotonic=clock, throttled=lambda: 7, **kw)


def messages(caplog):
    return [r.getMessage() for r in caplog.records]


def test_progress_line_names_phase_rates_and_throttling(caplog):
    clock = Clock()
    stats = RunStats(mode="complete", monotonic=clock)
    stats.phase = "receive"
    ticker = ticker_for(stats, clock)
    stats.received, stats.written, stats.completed, stats.empty_receive_retries = 120, 120, 120, 2
    clock.now = 59
    with caplog.at_level(logging.INFO):
        ticker.tick()
        assert messages(caplog) == []  # the interval has not passed
        clock.now = 60
        ticker.tick()
    (line,) = messages(caplog)
    assert line == (
        "Progress: receive: received 120 message(s), written 120, completed 120, 2.0 msg/s (last 60 s), "
        "2.0 msg/s overall, throttled 7, empty-receive retries 2, elapsed 60 s."
    )


def test_rate_covers_only_the_last_interval(caplog):
    clock = Clock()
    stats = RunStats(mode="peek", monotonic=clock)
    ticker = ticker_for(stats, clock)
    stats.received = 60
    clock.now = 60
    with caplog.at_level(logging.INFO):
        ticker.tick()
        stats.received = 60  # nothing in the second interval
        clock.now = 120
        ticker.tick()
    assert "0.0 msg/s (last 60 s), 0.5 msg/s overall" in messages(caplog)[1]


def test_thread_logs_with_a_short_interval_and_stops(caplog):
    stats = RunStats(mode="complete")
    stats.phase = "orphan scan"
    ticker = ProgressTicker(stats, interval=0.05, poll=0.01)
    with caplog.at_level(logging.INFO):
        ticker.start()
        deadline = time.monotonic() + 5
        while not any("Progress: orphan scan:" in m for m in messages(caplog)) and time.monotonic() < deadline:
            time.sleep(0.01)
        ticker.stop()
    assert any("Progress: orphan scan:" in m for m in messages(caplog))
    assert not ticker._thread.is_alive()


def test_terminate_logs_one_warning_with_removed_counts(caplog):
    clock = Clock()
    stats = RunStats(mode="complete", monotonic=clock)
    stats.phase = "receive"
    ticker = ticker_for(stats, clock)
    stats.received, stats.completed = 50, 48
    stats.terminate.set()
    with caplog.at_level(logging.INFO):
        ticker.tick()
        ticker.tick()
    (record,) = caplog.records
    assert record.levelno == logging.WARNING
    text = record.getMessage()
    assert "48 message(s) were already completed" in text and "imports no tables" in text


def test_terminate_line_per_mode():
    clock = Clock()
    cases = {
        "receive_and_delete": "30 message(s) were already deleted from the entity on receive",
        "defer_commit": "this run deferred 20 message(s); they stay in the entity",
        "peek": "no message was removed",
    }
    for mode, expected in cases.items():
        stats = RunStats(mode=mode, monotonic=clock, deleted_on_receive=30, deferred=20)
        assert expected in ticker_for(stats, clock).terminate_line()


def test_sigterm_only_sets_the_event_and_restore_puts_the_handler_back():
    before = signal.getsignal(signal.SIGTERM)
    event = threading.Event()
    restore = install_sigterm(event)
    try:
        os.kill(os.getpid(), signal.SIGTERM)
        assert event.wait(2)
    finally:
        restore()
    assert signal.getsignal(signal.SIGTERM) == before


def test_summary_line_has_msg_per_s():
    clock = Clock()
    stats = RunStats(mode="complete", monotonic=clock, received=30, stop_reason="idle")
    clock.now = 10
    assert "stop=idle msg_per_s=3.0 duration_s=10.0" in stats.summary_line()
