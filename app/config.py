"""Odczyt i walidacja zmiennych środowiskowych."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast, get_args

Orientation = Literal["any", "landscape", "portrait"]

# Te same zakresy obowiązują w zmiennych środowiskowych i w parametrach URL.
MIN_SIDE, MAX_SIDE = 16, 4096
MIN_QUALITY, MAX_QUALITY = 1, 95
MIN_INTERVAL, MAX_INTERVAL = 3, 86400
MIN_CROP, MAX_CROP = 0, 50


class ConfigError(ValueError):
    """Błędna wartość zmiennej środowiskowej."""


@dataclass(frozen=True, slots=True)
class Settings:
    photos_dir: Path
    default_width: int | None
    default_height: int | None
    default_orientation: Orientation
    default_quality: int
    default_interval: int
    default_crop: int
    rescan_minutes: int


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    return Settings(
        photos_dir=Path(_text(env, "PHOTOS_DIR") or "/photos"),
        default_width=_integer(env, "DEFAULT_WIDTH", None, MIN_SIDE, MAX_SIDE),
        default_height=_integer(env, "DEFAULT_HEIGHT", None, MIN_SIDE, MAX_SIDE),
        default_orientation=_orientation(env, "DEFAULT_ORIENTATION"),
        default_quality=_integer(env, "DEFAULT_QUALITY", 85, MIN_QUALITY, MAX_QUALITY),
        default_interval=_integer(env, "DEFAULT_INTERVAL", 30, MIN_INTERVAL, MAX_INTERVAL),
        default_crop=_integer(env, "DEFAULT_CROP", 0, MIN_CROP, MAX_CROP),
        rescan_minutes=_integer(env, "RESCAN_MINUTES", 60, 0),
    )


def _text(env: Mapping[str, str], name: str) -> str:
    return env.get(name, "").strip()


def _integer[Default: (int, None)](
    env: Mapping[str, str], name: str, default: Default, low: int, high: int | None = None
) -> int | Default:
    text = _text(env, name)
    if not text:
        return default
    expected = f"od {low}" if high is None else f"od {low} do {high}"
    message = f"{name}: oczekiwano liczby całkowitej {expected}, jest {text!r}"
    try:
        value = int(text)
    except ValueError:
        raise ConfigError(message) from None
    if value < low or (high is not None and value > high):
        raise ConfigError(message)
    return value


def _orientation(env: Mapping[str, str], name: str) -> Orientation:
    text = _text(env, name) or "any"
    allowed = get_args(Orientation)
    if text not in allowed:
        raise ConfigError(
            f"{name}: oczekiwano jednej z wartości {', '.join(allowed)}, jest {text!r}"
        )
    return cast(Orientation, text)
