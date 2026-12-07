"""Analyse CardioHub_calibration.csv from the SKSE plugin (Phase 1b).

Groups rows by target speed, drops the settling period after each change, and fits how many
km/h of real in-game ground speed one SpeedMult point gives. The fitted
`kmh_at_speedmult_100` goes into the plugin's CardioHub.toml.
"""

from __future__ import annotations

import csv
import statistics
from dataclasses import dataclass
from pathlib import Path

SETTLE_S = 3.0  # ignore rows this soon after the target changes
MIN_KMH = 0.5  # below this the character is effectively standing still


@dataclass(frozen=True)
class Row:
    t_s: float
    target_kmh: float
    speedmult_set: float
    measured_kmh: float
    sprinting: bool
    walking: bool


@dataclass(frozen=True)
class StepResult:
    target_kmh: float
    speedmult: float
    samples: int
    measured_kmh: float  # median over steady samples
    error_pct: float  # (measured - target) / target with the current config
    kmh_at_100: float  # measured / speedmult * 100 for this step


@dataclass(frozen=True)
class Report:
    steps: list[StepResult]
    kmh_at_100: float | None  # recommended value (median over steps)
    nonlinearity_pct: float | None  # max spread of per-step kmh_at_100 around the median
    skipped_sprint: int
    skipped_walk: int


def read_rows(path: Path) -> list[Row]:
    with path.open(newline="", encoding="utf-8") as fh:
        return [
            Row(
                t_s=float(r["t_s"]),
                target_kmh=float(r["target_kmh"]),
                speedmult_set=float(r["speedmult_set"]),
                measured_kmh=float(r["measured_kmh"]),
                sprinting=r["sprinting"] == "1",
                walking=r["walking"] == "1",
            )
            for r in csv.DictReader(fh)
        ]


def analyse(rows: list[Row]) -> Report:
    steady: dict[float, list[Row]] = {}
    skipped_sprint = skipped_walk = 0
    changed_at = None
    previous = None
    for row in rows:
        if row.target_kmh != previous:
            changed_at, previous = row.t_s, row.target_kmh
        if row.t_s - changed_at < SETTLE_S or row.target_kmh <= 0:
            continue
        if row.sprinting:
            skipped_sprint += 1
            continue
        if row.walking:
            # Walk animation has its own base speed; it is reported, not mixed into the fit.
            skipped_walk += 1
            continue
        steady.setdefault(row.target_kmh, []).append(row)

    steps = []
    for target, group in sorted(steady.items()):
        measured = statistics.median(r.measured_kmh for r in group)
        mult = statistics.median(r.speedmult_set for r in group)
        if measured < MIN_KMH or mult <= 0:
            continue  # not actually moving: auto-run off, blocked, or in a menu
        steps.append(
            StepResult(
                target_kmh=target,
                speedmult=mult,
                samples=len(group),
                measured_kmh=measured,
                error_pct=(measured - target) / target * 100,
                kmh_at_100=measured / mult * 100,
            )
        )

    if not steps:
        return Report([], None, None, skipped_sprint, skipped_walk)
    per_step = [s.kmh_at_100 for s in steps]
    best = statistics.median(per_step)
    spread = max(abs(k - best) / best * 100 for k in per_step)
    return Report(steps, best, spread, skipped_sprint, skipped_walk)


def format_report(report: Report) -> str:
    lines = ["target km/h | SpeedMult | samples | measured km/h | error  | km/h @100"]
    for s in report.steps:
        lines.append(
            f"{s.target_kmh:11.1f} | {s.speedmult:9.1f} | {s.samples:7d} | "
            f"{s.measured_kmh:13.2f} | {s.error_pct:+5.1f}% | {s.kmh_at_100:9.2f}"
        )
    if report.kmh_at_100 is None:
        lines.append(
            "\nNo steady moving samples. Was auto-move on (and Always Run, not walking) "
            "while the profile played?"
        )
    else:
        lines.append(f"\nRecommended kmh_at_speedmult_100 = {report.kmh_at_100:.2f}")
        verdict = "linear enough" if report.nonlinearity_pct <= 10 else "NOT linear: use a table"
        lines.append(f"Per-step spread: ±{report.nonlinearity_pct:.1f}% ({verdict})")
    if report.skipped_sprint:
        n = report.skipped_sprint
        lines.append(f"Skipped {n} sprinting rows (don't sprint while testing).")
    if report.skipped_walk:
        n = report.skipped_walk
        lines.append(f"Skipped {n} walking rows (walk speed is calibrated apart).")
    return "\n".join(lines)
