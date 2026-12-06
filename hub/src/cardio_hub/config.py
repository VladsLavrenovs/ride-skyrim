"""Hub configuration: typed sections loaded from TOML (see config.example.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, get_type_hints


class ConfigError(ValueError):
    """Raised for unknown keys, wrong types or invalid values in the config file."""


@dataclass(frozen=True)
class UserConfig:
    weight_kg: float = 0.0
    height_cm: float = 0.0
    age: int = 0
    sex: str = ""
    bike_kg: float = 8.5


@dataclass(frozen=True)
class NetworkConfig:
    skyrim_host: str = "127.0.0.1"
    skyrim_port: int = 47800
    telemetry_port: int = 47801
    api_bind: str = "127.0.0.1"
    api_port: int = 8080
    api_token: str = ""


@dataclass(frozen=True)
class TrainerConfig:
    adapter: str = "ftms_ble"
    name_filter: str = ""


@dataclass(frozen=True)
class HrConfig:
    source: str = "ble"
    name_filter: str = ""


@dataclass(frozen=True)
class WalkingPadConfig:
    enabled: bool = False
    protocol: str = "auto"
    incline_pct: float = 0.0


@dataclass(frozen=True)
class PhysicsConfig:
    crr: float = 0.004
    cda: float = 0.32
    drivetrain_loss: float = 0.025
    grade_scale: float = 0.5
    world_scale: float = 1.0


@dataclass(frozen=True)
class FitConfig:
    enabled: bool = True
    anchor_lat: float = 0.0
    anchor_lon: float = 0.0
    altitude_offset_m: float = 100.0
    skyrim_map_image: str = ""


@dataclass(frozen=True)
class StravaConfig:
    auto_upload: bool = False


@dataclass(frozen=True)
class ErgConfig:
    default_w: int = 150
    step_w: int = 5


@dataclass(frozen=True)
class Config:
    user: UserConfig = field(default_factory=UserConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)
    trainer: TrainerConfig = field(default_factory=TrainerConfig)
    hr: HrConfig = field(default_factory=HrConfig)
    walkingpad: WalkingPadConfig = field(default_factory=WalkingPadConfig)
    physics: PhysicsConfig = field(default_factory=PhysicsConfig)
    fit: FitConfig = field(default_factory=FitConfig)
    strava: StravaConfig = field(default_factory=StravaConfig)
    erg: ErgConfig = field(default_factory=ErgConfig)


_ALLOWED: dict[str, set[str]] = {
    "trainer.adapter": {"ftms_ble", "kickr_dircon", "antplus_fec", "fake"},
    "hr.source": {"ble", "kickr_bridge", "none"},
    "walkingpad.protocol": {"auto", "ftms", "kingsmith"},
    "user.sex": {"", "male", "female"},
}


def _coerce(where: str, expected: type, value: Any) -> Any:
    # bool is a subclass of int in Python, so check it explicitly.
    if expected is bool:
        if isinstance(value, bool):
            return value
    elif expected is float:
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
    elif expected is int:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    elif isinstance(value, expected):
        return value
    raise ConfigError(f"{where}: expected {expected.__name__}, got {type(value).__name__}")


def _build_section(name: str, cls: type, raw: Any) -> Any:
    if not isinstance(raw, dict):
        raise ConfigError(f"[{name}] must be a table")
    hints = get_type_hints(cls)
    known = {f.name for f in fields(cls)}
    unknown = set(raw) - known
    if unknown:
        raise ConfigError(f"[{name}] unknown key(s): {', '.join(sorted(unknown))}")
    values = {}
    for key, value in raw.items():
        where = f"{name}.{key}"
        values[key] = _coerce(where, hints[key], value)
        allowed = _ALLOWED.get(where)
        if allowed is not None and values[key] not in allowed:
            raise ConfigError(f"{where}: {value!r} is not one of {sorted(allowed)}")
    return cls(**values)


def parse_config(data: dict[str, Any]) -> Config:
    """Build a Config from an already-parsed TOML mapping. Missing keys use defaults."""
    hints = get_type_hints(Config)
    unknown = set(data) - set(hints)
    if unknown:
        raise ConfigError(f"unknown section(s): {', '.join(sorted(unknown))}")
    sections = {name: _build_section(name, hints[name], raw) for name, raw in data.items()}
    return Config(**sections)


def load_config(path: Path) -> Config:
    """Load and validate a TOML config file."""
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    return parse_config(data)
