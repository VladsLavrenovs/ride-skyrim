from pathlib import Path

import pytest

from cardio_hub import __version__
from cardio_hub.main import main

EXAMPLE = Path(__file__).resolve().parents[1] / "config.example.toml"


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_check_config_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", str(EXAMPLE), "check-config"]) == 0
    assert "OK" in capsys.readouterr().out


def test_check_config_missing_file(tmp_path: Path) -> None:
    assert main(["--config", str(tmp_path / "nope.toml"), "check-config"]) == 1


def test_check_config_invalid(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg = tmp_path / "config.toml"
    cfg.write_text("[user]\nweight = 70\n", encoding="utf-8")
    assert main(["--config", str(cfg), "check-config"]) == 1
    assert "unknown key" in capsys.readouterr().err


def test_unimplemented_commands_exit_2() -> None:
    assert main(["probe"]) == 2
    assert main(["erg", "150"]) == 2
