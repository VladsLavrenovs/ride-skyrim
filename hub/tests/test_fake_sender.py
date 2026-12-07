import json
import socket

import pytest

from cardio_hub import fake_sender
from cardio_hub.fake_sender import PROFILES, Step, profile_duration, run, speed_at
from cardio_hub.main import main
from cardio_hub.stream import LiveSender

PROFILE = (Step(1, 0), Step(2, 10), Step(1, 20))


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [(0, 0), (0.99, 0), (1.0, 10), (2.99, 10), (3.0, 20), (3.99, 20), (4.0, None), (99, None)],
)
def test_speed_at_steps(elapsed: float, expected: float | None) -> None:
    assert speed_at(PROFILE, elapsed) == expected


def test_speed_at_loops() -> None:
    assert speed_at(PROFILE, 4.5, loop=True) == 0
    assert speed_at(PROFILE, 5.5, loop=True) == 10


def test_empty_profile_ends_immediately() -> None:
    assert speed_at((), 0) is None


def test_builtin_profiles_start_and_end_stopped() -> None:
    for name, profile in PROFILES.items():
        assert profile[0].speed_kmh == 0, name
        assert profile[-1].speed_kmh == 0, name
        assert profile_duration(profile) > 0, name


def test_sweep_covers_walk_to_fast_ride() -> None:
    speeds = {s.speed_kmh for s in PROFILES["sweep"]}
    assert min(speeds - {0}) <= 3
    assert max(speeds) >= 40


@pytest.fixture
def receiver() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(2)
    yield sock
    sock.close()


def _drain(sock: socket.socket) -> list[dict]:
    packets = []
    sock.settimeout(0.3)
    try:
        while True:
            packets.append(json.loads(sock.recv(2048)))
    except TimeoutError:
        return packets


async def test_run_streams_profile_then_idle(receiver: socket.socket) -> None:
    profile = (Step(0.1, 10), Step(0.1, 20))
    with LiveSender("127.0.0.1", receiver.getsockname()[1]) as sender:
        sent = await run(sender, profile, rate_hz=100)
    packets = _drain(receiver)
    assert len(packets) == sent
    assert 10 <= sent <= 30
    speeds = [p["speed_kmh"] for p in packets[:-1]]
    assert speeds == sorted(speeds) and set(speeds) == {10.0, 20.0}
    assert packets[-1]["mode"] == "idle"
    assert [p["seq"] for p in packets] == list(range(1, sent + 1))
    # distance is integrated from speed: about 0.1 s at 10 km/h + 0.1 s at 20 km/h ≈ 0.83 m
    assert packets[-1]["distance_m"] == pytest.approx(0.83, abs=0.3)


def test_cli_fake_send_constant_speed(
    receiver: socket.socket, capsys: pytest.CaptureFixture[str]
) -> None:
    port = str(receiver.getsockname()[1])
    args = ["fake-send", "--port", port, "--speed", "12", "--duration", "0.1", "--rate", "50"]
    assert main(args) == 0
    packets = _drain(receiver)
    assert packets[0]["speed_kmh"] == 12.0
    assert packets[0]["mode"] == "ride"
    assert packets[-1]["mode"] == "idle"
    assert "12 km/h" in capsys.readouterr().out


def test_cli_walk_profile_defaults_to_walk_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = {}

    async def fake_run(sender, profile, **kwargs):  # type: ignore[no-untyped-def]
        seen.update(kwargs, profile=profile)
        return 1

    monkeypatch.setattr(fake_sender, "run", fake_run)
    assert main(["fake-send", "--profile", "walk", "--port", "9"]) == 0
    assert seen["mode"] == "walk"
    assert seen["profile"] == PROFILES["walk"]
