"""The stop drain against the REAL azure-servicebus 7.14.3 receive code.

``ServiceBusReceiver._receive`` and the pyamqp ``ReceiveClient._client_run`` / ``_message_received`` are the
SDK's own; only the link and the connection are stubs. The stub link records every flow frame, the stub
connection hands out messages the way the broker would against the link credit. The drain must send no flow
frame (a flow orders prefetch + 1 more messages that would stay locked). The test also fails when an SDK update
renames the private attributes ``next_drain_ask`` reads."""

from datetime import UTC, datetime

import pytest
from azure.servicebus import ServiceBusClient, ServiceBusReceiveMode
from azure.servicebus._pyamqp.client import ReceiveClient
from azure.servicebus._pyamqp.message import Message

from receiver import next_drain_ask
from tests.unit.test_receive_loop import build

PREFETCH = 10
SAS = "Endpoint=sb://ns.servicebus.windows.net/;SharedAccessKeyName=k;SharedAccessKey=c2VjcmV0"


class StubLink:
    def __init__(self) -> None:
        self.current_link_credit = 0
        self.flows: list[int] = []

    def flow(self, *, link_credit=None, **kwargs):
        self.current_link_credit = link_credit
        self.flows.append(link_credit)


class StubConnection:
    """Each ``listen`` (one ``do_work`` step) delivers up to ``per_step`` of the ``available`` messages, within
    the link credit."""

    def __init__(self, client, link, *, available, per_step):
        self.client, self.link, self.available, self.per_step, self.next_seq = client, link, available, per_step, 1

    def listen(self, wait=None, **kwargs):
        for _ in range(min(self.link.current_link_credit, self.per_step, self.available)):
            self.link.current_link_credit -= 1
            self.available -= 1
            message = Message(
                data=[b"x"],
                message_annotations={
                    b"x-opt-sequence-number": self.next_seq,
                    b"x-opt-enqueued-time": int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000),
                },
            )
            self.next_seq += 1
            self.client._message_received((0, self.next_seq, b"t"), message)


def real_receiver(*, available, per_step):
    sb_client = ServiceBusClient.from_connection_string(SAS)
    receiver = sb_client.get_queue_receiver(
        "q", prefetch_count=PREFETCH, receive_mode=ServiceBusReceiveMode.RECEIVE_AND_DELETE, keep_alive=0
    )
    handler = ReceiveClient("ns.servicebus.windows.net", "q", link_credit=PREFETCH + 1)
    link = StubLink()
    handler._link = link
    handler._connection = StubConnection(handler, link, available=available, per_step=per_step)
    handler.client_ready = lambda: True
    receiver._handler = handler
    receiver._running = True
    return receiver, handler, link


@pytest.mark.parametrize(
    ("name", "available", "per_step", "first_count", "expected_drained"),
    [
        ("queue and credit", 100, 3, 1, 10),  # 2 queued + 8 credit
        ("queue only", 100, 11, 1, 10),  # all of the credit arrived: 10 queued, credit 0
        ("credit only", 100, 3, 3, 8),  # nothing queued, 8 credit left
        ("partial arrival, then nothing more", 6, 3, 1, 5),  # 2 queued + 3 arrive; the other 5 credit never does
    ],
)
def test_the_drain_sends_no_flow_frame(broker, name, available, per_step, first_count, expected_drained):
    receiver, handler, link = real_receiver(available=available, per_step=per_step)
    loop, _, _, _ = build(broker)
    loop._received_on_receiver = True
    first = receiver.receive_messages(max_message_count=first_count, max_wait_time=1)
    assert len(first) == first_count and link.flows == [PREFETCH + 1]  # the one flow: ordered by the first receive
    drained: list = []
    loop._drain_passes(receiver, drained.extend)
    assert len(drained) == expected_drained, name
    assert link.flows == [PREFETCH + 1], name  # no further flow: nothing more was ordered
    assert handler._received_messages.qsize() == 0 and next_drain_ask(receiver) in (0, link.current_link_credit)
