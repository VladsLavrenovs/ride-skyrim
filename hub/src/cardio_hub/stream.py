"""Hub -> Skyrim live packet (protocol v1, see docs/protocol.md) and a UDP sender."""

from __future__ import annotations

import contextlib
import json
import socket
import time
from dataclasses import asdict, dataclass
from typing import Literal

PROTOCOL_VERSION = 1

Mode = Literal["ride", "walk", "idle"]


@dataclass(frozen=True)
class LiveState:
    """Everything in a live packet except the envelope (v, seq, t)."""

    mode: Mode = "idle"
    power_w: int = 0
    cadence_rpm: int = 0
    hr_bpm: int | None = None
    speed_kmh: float = 0.0
    grade_pct: float = 0.0
    distance_m: float = 0.0
    kcal: float = 0.0
    erg_target_w: int | None = None
    session_id: str | None = None
    paused: bool = False


def encode_packet(state: LiveState, seq: int, t: float | None = None) -> bytes:
    """Serialize one live packet as compact UTF-8 JSON."""
    body = {"v": PROTOCOL_VERSION, "seq": seq, "t": round(time.time() if t is None else t, 3)}
    for key, value in asdict(state).items():
        body[key] = round(value, 2) if isinstance(value, float) else value
    return json.dumps(body, separators=(",", ":")).encode()


class LiveSender:
    """Sends live packets over UDP with a monotonically increasing sequence number.

    Uses a plain non-blocking socket: UDP sends don't block in practice, and this avoids
    asyncio datagram transports dropping buffered packets on close (Windows proactor loop).
    """

    def __init__(self, host: str, port: int) -> None:
        self._addr = (host, port)
        self._seq = 0
        self._sock: socket.socket | None = None

    @property
    def seq(self) -> int:
        return self._seq

    def open(self) -> None:
        family = socket.AF_INET6 if ":" in self._addr[0] else socket.AF_INET
        self._sock = socket.socket(family, socket.SOCK_DGRAM)
        self._sock.setblocking(False)

    def send(self, state: LiveState) -> None:
        if self._sock is None:
            raise RuntimeError("LiveSender.open() must be called first")
        self._seq += 1
        # Full buffer, or ICMP "port unreachable" from a previous send (nothing listening yet,
        # e.g. Skyrim not running): drop this packet, the next one follows in 0.1 s.
        with contextlib.suppress(BlockingIOError, ConnectionError):
            self._sock.sendto(encode_packet(state, self._seq), self._addr)

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def __enter__(self) -> LiveSender:
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
