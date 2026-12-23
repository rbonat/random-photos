from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.config import ConfigError, Settings, load_settings

DEFAULTS = Settings(
    photos_dir=Path("/photos"),
    default_width=None,
    default_height=None,
    default_orientation="any",
    default_quality=85,
    default_interval=30,
    default_crop=0,
    rescan_minutes=60,
)

ALL_NAMES = [
    "PHOTOS_DIR",
    "DEFAULT_WIDTH",
    "DEFAULT_HEIGHT",
    "DEFAULT_ORIENTATION",
    "DEFAULT_QUALITY",
    "DEFAULT_INTERVAL",
    "DEFAULT_CROP",
    "RESCAN_MINUTES",
]


def test_defaults() -> None:
    assert load_settings({}) == DEFAULTS


@pytest.mark.parametrize("blank", ["", "  "])
def test_blank_means_missing(blank: str) -> None:
    assert load_settings(dict.fromkeys(ALL_NAMES, blank)) == DEFAULTS


def test_all_values() -> None:
    env = {
        "PHOTOS_DIR": "/data/zdjęcia",
        "DEFAULT_WIDTH": "1280",
        "DEFAULT_HEIGHT": "800",
        "DEFAULT_ORIENTATION": "landscape",
        "DEFAULT_QUALITY": "70",
        "DEFAULT_INTERVAL": "60",
        "DEFAULT_CROP": "10",
        "RESCAN_MINUTES": "0",
    }
    assert load_settings(env) == Settings(
        photos_dir=Path("/data/zdjęcia"),
        default_width=1280,
        default_height=800,
        default_orientation="landscape",
        default_quality=70,
        default_interval=60,
        default_crop=10,
        rescan_minutes=0,
    )


def test_reads_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEFAULT_WIDTH", "640")
    assert load_settings().default_width == 640


@pytest.mark.parametrize(
    ("name", "low", "high"),
    [
        ("DEFAULT_WIDTH", 16, 4096),
        ("DEFAULT_HEIGHT", 16, 4096),
        ("DEFAULT_QUALITY", 1, 95),
        ("DEFAULT_INTERVAL", 3, 86400),
        ("DEFAULT_CROP", 0, 50),
    ],
)
def test_range_limits(name: str, low: int, high: int) -> None:
    for value in (low, high):
        assert getattr(load_settings({name: str(value)}), name.lower()) == value
    for value in (low - 1, high + 1):
        with pytest.raises(ConfigError, match=name):
            load_settings({name: str(value)})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DEFAULT_WIDTH", "duzo"),
        ("DEFAULT_QUALITY", "8.5"),
        ("DEFAULT_ORIENTATION", "square"),
        ("RESCAN_MINUTES", "-1"),
    ],
)
def test_error_names_variable_and_value(name: str, value: str) -> None:
    with pytest.raises(ConfigError) as error:
        load_settings({name: value})
    assert name in str(error.value)
    assert value in str(error.value)


def test_settings_are_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        DEFAULTS.default_quality = 10  # type: ignore[misc]
