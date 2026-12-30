import io
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main as main_module
from app.config import load_settings
from app.library import Library
from app.main import create_app, scan_periodically

LANDSCAPE, PORTRAIT = (600, 400), (400, 600)
PAGE_SOURCE = (Path(main_module.__file__).parent / "static" / "index.html").read_text("utf-8")


def add_photo(path: Path, size: tuple[int, int] = LANDSCAPE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.effect_noise(size, 60).convert("RGB").save(path)
    return path


@contextmanager
def running(root: Path, **env: str) -> Iterator[TestClient]:
    """Serwis po zakończonym pierwszym skanie."""
    with TestClient(create_app(load_settings({"PHOTOS_DIR": str(root), **env}))) as client:
        deadline = time.monotonic() + 5
        while client.get("/health").json()["scanning"]:
            assert time.monotonic() < deadline, "skan się nie skończył"
            time.sleep(0.01)
        yield client


def size_of(response: Any) -> tuple[int, int]:
    assert response.status_code == 200, response.text
    return Image.open(io.BytesIO(response.content)).size


def attribute(html: str, name: str) -> str:
    match = re.search(rf'\b{name}="([^"]*)"', html)
    assert match, f"brak atrybutu {name}"
    return unescape(match[1])


def photo_query(html: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(attribute(html, "data-photo")).query)


# Zdjęcie


def test_random_photo(tmp_path: Path) -> None:
    add_photo(tmp_path / "x" / "a.png")
    with running(tmp_path) as client:
        response = client.get("/random.jpg")
    assert response.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(response.content)).format == "JPEG"
    assert size_of(response) == LANDSCAPE


@pytest.mark.parametrize(
    ("query", "expected"),
    [("w=300&h=300", (300, 200)), ("w=300", (300, 200)), ("h=100", (150, 100))],
)
def test_size_from_url(tmp_path: Path, query: str, expected: tuple[int, int]) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client:
        assert size_of(client.get(f"/random.jpg?{query}")) == expected


def test_crop_from_url_and_environment(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path, DEFAULT_WIDTH="320", DEFAULT_HEIGHT="200") as client:
        assert size_of(client.get("/random.jpg")) == (300, 200)
        assert size_of(client.get("/random.jpg?crop=10")) == (320, 200)
    with running(tmp_path, DEFAULT_CROP="10") as client:
        assert size_of(client.get("/random.jpg?w=320&h=200")) == (320, 200)
        assert size_of(client.get("/random.jpg?w=320&h=200&crop=0")) == (300, 200)


def test_orientation_from_url(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg", LANDSCAPE)
    add_photo(tmp_path / "b.jpg", PORTRAIT)
    with running(tmp_path) as client:
        for _ in range(5):
            assert size_of(client.get("/random.jpg?orientation=landscape")) == LANDSCAPE
            assert size_of(client.get("/random.jpg?orientation=portrait")) == PORTRAIT


def test_quality_from_url(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client:
        low, high = (len(client.get(f"/random.jpg?q={q}").content) for q in (10, 95))
    assert low < high


# Pierwszeństwo: URL, potem zmienna środowiskowa


def test_url_wins_over_environment(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg", LANDSCAPE)
    add_photo(tmp_path / "b.jpg", PORTRAIT)
    env = {
        "DEFAULT_WIDTH": "300",
        "DEFAULT_HEIGHT": "300",
        "DEFAULT_ORIENTATION": "landscape",
        "DEFAULT_QUALITY": "10",
    }
    with running(tmp_path, **env) as client:
        default = client.get("/random.jpg")
        assert size_of(default) == (300, 200)
        assert size_of(client.get("/random.jpg?w=150")) == (150, 100)
        assert size_of(client.get("/random.jpg?orientation=portrait")) == (200, 300)
        assert len(client.get("/random.jpg?q=95").content) > len(default.content)


def test_page_url_wins_over_environment(tmp_path: Path) -> None:
    env = {
        "DEFAULT_WIDTH": "300",
        "DEFAULT_HEIGHT": "200",
        "DEFAULT_ORIENTATION": "landscape",
        "DEFAULT_QUALITY": "10",
        "DEFAULT_CROP": "5",
        "DEFAULT_INTERVAL": "60",
    }
    with running(tmp_path, **env) as client:
        default = client.get("/").text
        custom = client.get("/?w=500&orientation=portrait&q=70&crop=20&interval=5").text
    assert photo_query(default) == {
        "w": ["300"],
        "h": ["200"],
        "orientation": ["landscape"],
        "q": ["10"],
        "crop": ["5"],
    }
    assert attribute(default, "data-interval") == "60"
    assert photo_query(custom) == {
        "w": ["500"],
        "h": ["200"],
        "orientation": ["portrait"],
        "q": ["70"],
        "crop": ["20"],
    }
    assert attribute(custom, "data-interval") == "5"


# Błędy


@pytest.mark.parametrize("path", ["/", "/random.jpg"])
@pytest.mark.parametrize(
    "query",
    [
        "w=15",
        "w=4097",
        "w=0",
        "h=15",
        "h=4097",
        "w=abc",
        "q=0",
        "q=96",
        "orientation=square",
        "crop=-1",
        "crop=51",
    ],
)
def test_invalid_parameter(tmp_path: Path, path: str, query: str) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client:
        response = client.get(f"{path}?{query}")
    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("interval", ["2", "86401", "x"])
def test_invalid_interval(tmp_path: Path, interval: str) -> None:
    with running(tmp_path) as client:
        assert client.get(f"/?interval={interval}").status_code == 422


def test_range_limits_are_allowed(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client:
        for query in ("w=16&h=16&q=1", "w=4096&h=4096&q=95"):
            assert client.get(f"/random.jpg?{query}").status_code == 200
        for interval in (3, 86400):
            assert client.get(f"/?interval={interval}").status_code == 200


def test_first_scan_in_progress(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = threading.Event()
    original = Library.scan

    def slow_scan(library: Library) -> None:
        release.wait(5)
        original(library)

    monkeypatch.setattr(Library, "scan", slow_scan)
    add_photo(tmp_path / "a.jpg")
    with TestClient(create_app(load_settings({"PHOTOS_DIR": str(tmp_path)}))) as client:
        response = client.get("/random.jpg")
        assert client.get("/health").json()["scanning"] is True
        assert client.get("/").status_code == 200
        release.set()
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    assert response.headers["cache-control"] == "no-store"


def test_nothing_matches(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg", LANDSCAPE)
    with running(tmp_path) as client:
        response = client.get("/random.jpg?orientation=portrait")
    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"


def test_empty_directory(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.get("/random.jpg").status_code == 404


def test_broken_files_are_replaced(tmp_path: Path) -> None:
    good = add_photo(tmp_path / "good.jpg", PORTRAIT)
    missing, damaged = add_photo(tmp_path / "missing.jpg"), add_photo(tmp_path / "damaged.jpg")
    with running(tmp_path) as client:
        missing.unlink()
        damaged.write_bytes(b"to nie jest zdjecie")
        for _ in range(10):
            assert size_of(client.get("/random.jpg")) == PORTRAIT
        assert client.get("/health").json()["photos"] == 1
    assert good.exists()


def test_gives_up_after_five_broken_files(tmp_path: Path) -> None:
    photos = [add_photo(tmp_path / f"secret{i}.jpg") for i in range(12)]
    with running(tmp_path) as client:
        for photo in photos:
            photo.unlink()
        response = client.get("/random.jpg")
        assert client.get("/health").json()["photos"] == 7
    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert "secret" not in response.text


# Nagłówki i stan


def test_no_store(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client:
        for path in ("/", "/random.jpg"):
            assert client.get(path).headers["cache-control"] == "no-store"


def test_health(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg", LANDSCAPE)
    add_photo(tmp_path / "b.jpg", PORTRAIT)
    add_photo(tmp_path / "c.jpg", (300, 300))
    with running(tmp_path) as client:
        assert client.get("/health").json() == {
            "status": "ok",
            "photos": 3,
            "landscape": 1,
            "portrait": 1,
            "scanning": False,
        }


def test_only_documented_addresses(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == 404


# Działanie w tle


def test_at_most_two_photos_at_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock = threading.Lock()
    active = peak = 0

    def render(*_: Any) -> bytes:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return b"jpeg"

    monkeypatch.setattr(main_module, "render_jpeg", render)
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client, ThreadPoolExecutor(6) as pool:
        codes = [r.status_code for r in pool.map(client.get, ["/random.jpg"] * 6)]
    assert codes == [200] * 6
    assert peak == 2


class FakeStop(threading.Event):
    """Zapisuje czasy czekania i kończy pętlę po trzecim skanie."""

    def __init__(self) -> None:
        super().__init__()
        self.waits: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        return len(self.waits) == 3


class FakeLibrary:
    def __init__(self) -> None:
        self.scans = 0

    def scan(self) -> None:
        self.scans += 1
        if self.scans == 1:
            raise RuntimeError("awaria skanu")


def test_rescans_even_after_failed_scan(caplog: pytest.LogCaptureFixture) -> None:
    library, stop = FakeLibrary(), FakeStop()
    with caplog.at_level(logging.ERROR):
        scan_periodically(library, 7, stop)  # type: ignore[arg-type]
    assert library.scans == 3
    assert stop.waits == [420, 420, 420]
    assert "awaria skanu" in caplog.text


def test_zero_disables_rescan() -> None:
    library, stop = FakeLibrary(), FakeStop()
    scan_periodically(library, 0, stop)  # type: ignore[arg-type]
    assert library.scans == 1
    assert stop.waits == []


def test_invalid_environment_stops_start_with_message() -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=Path(__file__).parent.parent,
        env={**os.environ, "DEFAULT_WIDTH": "abc", "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
    )
    assert result.returncode != 0
    assert "DEFAULT_WIDTH" in result.stderr
    assert "Traceback" not in result.stderr


# Strona


def test_page_without_size_uses_window(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        html = client.get("/").text
        with_width = client.get("/?w=500").text
    assert attribute(html, "data-window-size") == "true"
    assert photo_query(html) == {"orientation": ["any"], "q": ["85"], "crop": ["0"]}
    assert attribute(html, "data-interval") == "30"
    # Jeden podany wymiar wystarcza, drugi pozostaje nieograniczony.
    assert attribute(with_width, "data-window-size") == "false"
    assert photo_query(with_width)["w"] == ["500"]
    assert "h" not in photo_query(with_width)


def test_page_works_without_javascript(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg")
    with running(tmp_path) as client:
        response = client.get("/?interval=45&w=300&h=300")
        fallback = "".join(re.findall(r"<noscript>(.*?)</noscript>", response.text, re.DOTALL))
        assert response.headers["content-type"].startswith("text/html")
        assert re.search(r'<meta http-equiv="refresh" content="45">', fallback)
        link = attribute(fallback, "href")
        assert client.get(f"/{link}").text == response.text
        assert size_of(client.get(f"/{attribute(fallback, 'src')}")) == (300, 200)
    assert "{{" not in response.text


def test_page_opens_without_safari_bars_from_home_screen(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        html = client.get("/").text
    assert '<meta name="apple-mobile-web-app-capable" content="yes">' in html
    assert '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">' in html


@pytest.mark.parametrize(
    "forbidden",
    [
        r"\b(let|const|class|async|await)\s",
        r"=>",
        r"`",
        r"\bfetch\b",
        r"\bPromise\b",
        r"\bflex\b",
        r"\bgrid\b",
        r"object-fit",
        r"var\(",
        r"\d(vh|vw)\b",
        r"(src|href)=\"(https?:)?//",
    ],
)
def test_page_is_compatible_with_android_3(forbidden: str) -> None:
    assert not re.search(forbidden, PAGE_SOURCE)
