"""Scripted speed profiles streamed as live packets (Phase 1b Skyrim movement spike).

No devices involved: speed comes straight from a profile, so the Skyrim side can be tested
and calibrated before the real hub exists.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from cardio_hub.stream import LiveSender, LiveState, Mode


@dataclass(frozen=True)
class Step:
    duration_s: float
    speed_kmh: float


# Long enough steps for speed to settle and be measured in game.
PROFILES: dict[str, tuple[Step, ...]] = {
    # Calibration sweep: hold each speed 15 s, from walking pace to a fast ride.
    "sweep": (
        Step(5, 0),
        *(Step(15, kmh) for kmh in (3, 5, 8, 10, 15, 20, 25, 30, 35, 40)),
        Step(10, 0),
    ),
    # Simple ride: build up, hold, stop. Checks responsiveness and coasting.
    "ride": (Step(5, 0), Step(20, 15), Step(30, 30), Step(20, 20), Step(10, 0)),
    # Walking-pad speeds.
    "walk": (Step(5, 0), Step(30, 3), Step(30, 4.5), Step(30, 6), Step(10, 0)),
}


def profile_duration(profile: tuple[Step, ...]) -> float:
    return sum(step.duration_s for step in profile)


def speed_at(profile: tuple[Step, ...], elapsed_s: float, *, loop: bool = False) -> float | None:
    """Speed at `elapsed_s` into the profile; None once a non-looping profile has ended."""
    total = profile_duration(profile)
    if total <= 0:
        return None
    if loop:
        elapsed_s %= total
    elif elapsed_s >= total:
        return None
    for step in profile:
        if elapsed_s < step.duration_s:
            return step.speed_kmh
        elapsed_s -= step.duration_s
    return profile[-1].speed_kmh  # float rounding at the very end


def constant(speed_kmh: float, duration_s: float) -> tuple[Step, ...]:
    return (Step(duration_s, speed_kmh),)


async def run(
    sender: LiveSender,
    profile: tuple[Step, ...],
    *,
    mode: Mode = "ride",
    rate_hz: float = 10.0,
    loop: bool = False,
    clock: Callable[[], float] = time.monotonic,
    on_tick: Callable[[float, LiveState], None] | None = None,
) -> int:
    """Stream the profile at `rate_hz`; ends with one idle packet. Returns packets sent."""
    period = 1.0 / rate_hz
    start = last = clock()
    distance_m = 0.0
    sent = 0
    session_id = time.strftime("%Y-%m-%dT%H-%M-%S")
    while True:
        now = clock()
        elapsed = now - start
        speed = speed_at(profile, elapsed, loop=loop)
        if speed is None:
            break
        distance_m += speed / 3.6 * (now - last)
        last = now
        state = LiveState(
            mode=mode,
            speed_kmh=speed,
            cadence_rpm=85 if speed > 0 and mode == "ride" else 0,
            distance_m=distance_m,
            session_id=session_id,
        )
        sender.send(state)
        sent += 1
        if on_tick is not None:
            on_tick(elapsed, state)
        await asyncio.sleep(max(0.0, start + sent * period - clock()))
    sender.send(LiveState(mode="idle", distance_m=distance_m, session_id=session_id))
    return sent + 1
