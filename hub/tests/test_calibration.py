from collections.abc import Callable
from pathlib import Path

import pytest

from cardio_hub.calibration import analyse, format_report, read_rows
from cardio_hub.main import main

HEADER = (
    "t_s,seq,fresh,mode,target_kmh,speedmult_set,speedmult_actual,measured_kmh,"
    "running,sprinting,walking,pos_x,pos_y,pos_z\n"
)


def write_csv(
    path: Path,
    targets: list[float],
    *,
    true_kmh_at_100: Callable[[float], float] = lambda _: 25.0,
    step_s: float = 10.0,
    hz: float = 5.0,
    sprinting_target: float | None = None,
) -> Path:
    """Synthetic plugin output: the config assumes 20 km/h @ SpeedMult 100."""
    lines = [HEADER]
    t = 0.0
    for target in targets:
        mult = target / 20.0 * 100
        for i in range(int(step_s * hz)):
            # First second after a change: still accelerating, should be ignored.
            settled = i / hz >= 1.0
            measured = mult * true_kmh_at_100(target) / 100 if settled else 0.0
            sprint = 1 if target == sprinting_target else 0
            lines.append(f"{t:.2f},1,1,ride,{target},{mult},{mult},{measured},1,{sprint},0,0,0,0\n")
            t += 1 / hz
    path.write_text("".join(lines), encoding="utf-8")
    return path


def test_recovers_true_scale_and_reports_error(tmp_path: Path) -> None:
    rows = read_rows(write_csv(tmp_path / "c.csv", [0, 5, 10, 20, 30, 0]))
    report = analyse(rows)
    assert report.kmh_at_100 == pytest.approx(25.0)
    assert report.nonlinearity_pct == pytest.approx(0.0)
    assert [s.target_kmh for s in report.steps] == [5, 10, 20, 30]
    # Config thinks 20 km/h @100 but the game gives 25: everything is 25% too fast.
    assert all(s.error_pct == pytest.approx(25.0) for s in report.steps)
    assert "Recommended kmh_at_speedmult_100 = 25.00" in format_report(report)


def test_settling_rows_are_excluded(tmp_path: Path) -> None:
    report = analyse(read_rows(write_csv(tmp_path / "c.csv", [10], step_s=5)))
    # 5 s at 5 Hz = 25 rows; the first 3 s (SETTLE_S) are dropped.
    assert report.steps[0].samples == 10


def test_sprinting_rows_are_skipped(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "c.csv", [10, 20], sprinting_target=20)
    report = analyse(read_rows(path))
    assert [s.target_kmh for s in report.steps] == [10]
    assert report.skipped_sprint > 0
    assert "don't sprint" in format_report(report)


def test_nonlinear_response_is_flagged(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "c.csv", [5, 40], true_kmh_at_100=lambda t: 20 if t < 10 else 30)
    report = analyse(read_rows(path))
    assert report.nonlinearity_pct is not None and report.nonlinearity_pct > 10
    assert "NOT linear" in format_report(report)


def test_not_moving_gives_a_hint(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "c.csv", [10, 20], true_kmh_at_100=lambda _: 0.0)
    report = analyse(read_rows(path))
    assert report.kmh_at_100 is None
    assert "auto-move" in format_report(report)


def test_cli_calib_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_csv(tmp_path / "c.csv", [10, 20])
    assert main(["calib-report", str(path)]) == 0
    assert "Recommended" in capsys.readouterr().out


def test_cli_calib_report_bad_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    assert main(["calib-report", str(bad)]) == 1
    assert main(["calib-report", str(tmp_path / "missing.csv")]) == 1
