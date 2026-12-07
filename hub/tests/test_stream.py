import json
import socket

import pytest

from cardio_hub.stream import PROTOCOL_VERSION, LiveSender, LiveState, encode_packet

V1_FIELDS = {
    "v", "seq", "t", "mode", "power_w", "cadence_rpm", "hr_bpm", "speed_kmh", "grade_pct",
    "distance_m", "kcal", "erg_target_w", "session_id", "paused",
}  # fmt: skip


def test_encode_has_exactly_the_v1_fields() -> None:
    body = json.loads(encode_packet(LiveState(), seq=7, t=1733425000.1234))
    assert set(body) == V1_FIELDS
    assert body["v"] == PROTOCOL_VERSION == 1
    assert body["seq"] == 7
    assert body["t"] == 1733425000.123


def test_encode_rounds_floats_and_keeps_nulls() -> None:
    state = LiveState(mode="ride", speed_kmh=29.4444, distance_m=4210.567, hr_bpm=None)
    body = json.loads(encode_packet(state, seq=1, t=0))
    assert body["speed_kmh"] == 29.44
    assert body["distance_m"] == 4210.57
    assert body["hr_bpm"] is None
    assert body["mode"] == "ride"


def test_encode_is_compact() -> None:
    assert b" " not in encode_packet(LiveState(session_id="x"), seq=1, t=0)


@pytest.fixture
def receiver() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(2)
    yield sock
    sock.close()


def test_sender_delivers_packets_with_increasing_seq(receiver: socket.socket) -> None:
    port = receiver.getsockname()[1]
    with LiveSender("127.0.0.1", port) as sender:
        for kmh in (10.0, 20.0, 30.0):
            sender.send(LiveState(mode="ride", speed_kmh=kmh))
    packets = [json.loads(receiver.recv(2048)) for _ in range(3)]
    assert [p["seq"] for p in packets] == [1, 2, 3]
    assert [p["speed_kmh"] for p in packets] == [10.0, 20.0, 30.0]


def test_send_before_open_raises() -> None:
    with pytest.raises(RuntimeError):
        LiveSender("127.0.0.1", 9).send(LiveState())


def test_send_with_nothing_listening_does_not_raise() -> None:
    # Find a free port, then close it so nothing is listening there.
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    with LiveSender("127.0.0.1", port) as sender:
        for _ in range(5):
            sender.send(LiveState())
        assert sender.seq == 5
