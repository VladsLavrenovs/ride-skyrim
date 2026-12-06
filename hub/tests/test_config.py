from pathlib import Path

import pytest

from cardio_hub.config import Config, ConfigError, load_config, parse_config

EXAMPLE = Path(__file__).resolve().parents[1] / "config.example.toml"


def test_example_config_loads_and_matches_defaults() -> None:
    # The committed example must stay valid and in step with the dataclass defaults.
    assert load_config(EXAMPLE) == Config()


def test_example_config_has_no_personal_values() -> None:
    user = load_config(EXAMPLE).user
    assert (user.weight_kg, user.height_cm, user.age, user.sex) == (0, 0, 0, "")


def test_missing_sections_and_keys_use_defaults() -> None:
    cfg = parse_config({"user": {"weight_kg": 75}})
    assert cfg.user.weight_kg == 75.0
    assert cfg.physics.grade_scale == 0.5
    assert cfg.network.api_bind == "127.0.0.1"


def test_int_is_accepted_for_float_fields() -> None:
    cfg = parse_config({"physics": {"world_scale": 4}})
    assert cfg.physics.world_scale == 4.0
    assert isinstance(cfg.physics.world_scale, float)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"usr": {}}, "unknown section"),
        ({"user": {"wieght_kg": 70}}, "unknown key"),
        ({"user": {"weight_kg": "70"}}, "expected float"),
        ({"erg": {"default_w": 150.5}}, "expected int"),
        ({"erg": {"default_w": True}}, "expected int"),
        ({"walkingpad": {"enabled": 1}}, "expected bool"),
        ({"trainer": {"adapter": "zwift"}}, "not one of"),
        ({"user": "x"}, "must be a table"),
    ],
)
def test_invalid_config_is_rejected(data: dict, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse_config(data)


def test_malformed_toml_raises_config_error(tmp_path: Path) -> None:
    bad = tmp_path / "config.toml"
    bad.write_text("[user\nweight_kg = 1", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(bad)
