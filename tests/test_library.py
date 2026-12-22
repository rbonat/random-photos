import logging
import os
import shutil
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path

import pytest
from PIL import Image

from app import library as library_module
from app.config import Orientation
from app.imaging import UnreadableImageError, read_dimensions
from app.library import Library, Photo, Stats

LANDSCAPE, PORTRAIT, SQUARE = (60, 40), (40, 60), (50, 50)


def add_photo(path: Path, size: tuple[int, int] = LANDSCAPE, exif_orientation: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    exif = Image.Exif()
    exif[0x0112] = exif_orientation
    Image.new("RGB", size).save(path, exif=exif)
    return path


def scanned(root: Path) -> Library:
    library = Library(root)
    library.scan()
    return library


def picked(library: Library, orientation: Orientation = "any", times: int = 60) -> set[str]:
    photos = [library.pick(orientation) for _ in range(times)]
    return {photo.path.name for photo in photos if photo}


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Nazwy plików, których nagłówki przeczytał skan."""
    names: list[str] = []

    def spy(path: Path) -> tuple[int, int]:
        names.append(path.name)
        return read_dimensions(path)

    monkeypatch.setattr(library_module, "read_dimensions", spy)
    return names


def fail_scandir(monkeypatch: pytest.MonkeyPatch, broken: Path) -> None:
    original = os.scandir

    def scandir(path: Path) -> object:
        if Path(path) == broken:
            raise OSError(5, "Input/output error")
        return original(path)

    monkeypatch.setattr(library_module.os, "scandir", scandir)


# Skanowanie


def test_finds_photos_in_subdirectories(tmp_path: Path) -> None:
    for name in ("a.jpg", "x/b.JPEG", "x/y/c.png", "x/y/z/d.WebP"):
        add_photo(tmp_path / name)
    assert picked(scanned(tmp_path)) == {"a.jpg", "b.JPEG", "c.png", "d.WebP"}


def test_skips_unwanted_files(tmp_path: Path) -> None:
    kept = add_photo(tmp_path / "ok.jpg")
    outside = add_photo(tmp_path.parent / f"{tmp_path.name}-outside" / "outside.jpg")
    add_photo(tmp_path / ".hidden.jpg")
    add_photo(tmp_path / ".hidden" / "a.jpg")
    add_photo(tmp_path / "@eaDir" / "b.jpg")
    add_photo(tmp_path / "x" / "@eaDir" / "c.jpg")
    add_photo(tmp_path / "d.gif")
    (tmp_path / "notes.txt").write_text("tekst")
    (tmp_path / "directory.jpg").mkdir()
    (tmp_path / "link.jpg").symlink_to(kept)
    (tmp_path / "linked").symlink_to(outside.parent, target_is_directory=True)

    library = scanned(tmp_path)
    assert library.stats().photos == 1
    assert picked(library) == {"ok.jpg"}


def test_unreadable_header_is_not_indexed(tmp_path: Path) -> None:
    add_photo(tmp_path / "ok.jpg")
    (tmp_path / "broken.jpg").write_bytes(b"to nie jest obraz")
    assert picked(scanned(tmp_path)) == {"ok.jpg"}


def test_photo_entry(tmp_path: Path) -> None:
    path = add_photo(tmp_path / "a.jpg", LANDSCAPE, exif_orientation=6)
    stat = path.stat()
    assert scanned(tmp_path).pick("any") == Photo(path, stat.st_mtime_ns, stat.st_size, 40, 60)


def test_photos_are_available_during_first_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for index in range(3):
        add_photo(tmp_path / f"{index}.jpg")
    library = Library(tmp_path)
    seen: list[Stats] = []

    def spy(path: Path) -> tuple[int, int]:
        seen.append(library.stats())
        return read_dimensions(path)

    monkeypatch.setattr(library_module, "read_dimensions", spy)
    library.scan()
    assert [stats.photos for stats in seen] == [0, 1, 2]
    assert all(stats.scanning for stats in seen)


def test_scanning_is_true_until_first_scan_ends(tmp_path: Path) -> None:
    library = Library(tmp_path)
    assert library.stats() == Stats(photos=0, landscape=0, portrait=0, scanning=True)
    library.scan()
    assert not library.stats().scanning


# Ponowny skan


def test_rescan_without_changes_opens_nothing(tmp_path: Path, opened: list[str]) -> None:
    add_photo(tmp_path / "a.jpg")
    add_photo(tmp_path / "x" / "b.png", PORTRAIT)
    (tmp_path / "broken.jpg").write_bytes(b"to nie jest obraz")
    library = scanned(tmp_path)
    assert sorted(opened) == ["a.jpg", "b.png", "broken.jpg"]

    before = library.stats()
    opened.clear()
    library.scan()
    assert opened == []
    assert library.stats() == before


def test_rescan_reads_only_changes(tmp_path: Path, opened: list[str]) -> None:
    add_photo(tmp_path / "same.jpg")
    changed = add_photo(tmp_path / "changed.jpg", LANDSCAPE)
    deleted = add_photo(tmp_path / "deleted.jpg")
    library = scanned(tmp_path)

    add_photo(changed, PORTRAIT)
    os.utime(changed, ns=(1, 1))
    add_photo(tmp_path / "new.jpg", PORTRAIT)
    deleted.unlink()
    opened.clear()
    library.scan()
    assert sorted(opened) == ["changed.jpg", "new.jpg"]
    assert picked(library, "portrait") == {"changed.jpg", "new.jpg"}
    assert picked(library, "landscape") == {"same.jpg"}


def test_rescan_replaces_index_in_one_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    add_photo(tmp_path / "a.jpg")
    library = scanned(tmp_path)
    for name in ("b.jpg", "c.jpg"):
        add_photo(tmp_path / name)
    counts: list[int] = []

    def spy(path: Path) -> tuple[int, int]:
        counts.append(library.stats().photos)
        return read_dimensions(path)

    monkeypatch.setattr(library_module, "read_dimensions", spy)
    library.scan()
    assert counts == [1, 1]
    assert library.stats().photos == 3


def test_missing_directory_keeps_index(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    root = tmp_path / "photos"
    add_photo(root / "a.jpg")
    library = scanned(root)
    shutil.rmtree(root)
    with caplog.at_level(logging.WARNING):
        library.scan()
    assert library.stats() == Stats(photos=1, landscape=1, portrait=0, scanning=False)
    assert str(root) in caplog.text


def test_suddenly_empty_directory_keeps_index(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = add_photo(tmp_path / "a.jpg")
    library = scanned(tmp_path)
    path.unlink()
    with caplog.at_level(logging.WARNING):
        library.scan()
    assert library.stats().photos == 1
    assert str(tmp_path) in caplog.text


def test_unavailable_subdirectory_keeps_its_photos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_photo(tmp_path / "a.jpg")
    add_photo(tmp_path / "disk" / "x" / "b.jpg")
    library = scanned(tmp_path)
    fail_scandir(monkeypatch, tmp_path / "disk")
    library.scan()
    assert picked(library) == {"a.jpg", "b.jpg"}


def test_unknown_entry_type_does_not_stop_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_photo(tmp_path / "a.jpg")
    add_photo(tmp_path / "disk" / "b.jpg")
    library = scanned(tmp_path)

    class BrokenEntry:
        name = "disk"
        path = str(tmp_path / "disk")

        def is_dir(self, follow_symlinks: bool) -> bool:
            raise OSError(5, "Input/output error")

    def scandir(path: Path) -> object:
        with original(path) as entries:
            children = [BrokenEntry() if e.name == "disk" else e for e in entries]
        return nullcontext(children)

    original = os.scandir
    monkeypatch.setattr(library_module.os, "scandir", scandir)
    library.scan()
    assert picked(library) == {"a.jpg", "b.jpg"}


def test_directory_missing_at_start_is_found_later(tmp_path: Path) -> None:
    root = tmp_path / "photos"
    library = scanned(root)
    assert library.pick("any") is None
    assert not library.stats().scanning
    add_photo(root / "a.jpg")
    library.scan()
    assert picked(library) == {"a.jpg"}


def test_io_error_is_retried_on_next_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Chwilowy błąd dysku to nie to samo co uszkodzony plik."""
    path = add_photo(tmp_path / "a.jpg")

    def fail(_: Path) -> tuple[int, int]:
        raise UnreadableImageError("błąd") from OSError(5, "Input/output error")

    with monkeypatch.context() as patch:
        patch.setattr(library_module, "read_dimensions", fail)
        library = scanned(tmp_path)
    assert library.pick("any") is None
    library.scan()
    assert picked(library) == {path.name}


# Losowanie


def test_orientation_filter(tmp_path: Path) -> None:
    add_photo(tmp_path / "landscape.jpg", LANDSCAPE)
    add_photo(tmp_path / "portrait.jpg", PORTRAIT)
    add_photo(tmp_path / "phone.jpg", LANDSCAPE, exif_orientation=6)
    add_photo(tmp_path / "square.jpg", SQUARE)
    library = scanned(tmp_path)

    assert picked(library, "landscape") == {"landscape.jpg"}
    assert picked(library, "portrait") == {"portrait.jpg", "phone.jpg"}
    assert picked(library, "any") == {"landscape.jpg", "portrait.jpg", "phone.jpg", "square.jpg"}
    assert library.stats() == Stats(photos=4, landscape=1, portrait=2, scanning=False)


def test_nothing_matches(tmp_path: Path) -> None:
    add_photo(tmp_path / "square.jpg", SQUARE)
    library = scanned(tmp_path)
    assert library.pick("landscape") is None
    assert library.pick("portrait") is None


@pytest.mark.parametrize(("count", "history"), [(1, 0), (2, 1), (3, 1), (10, 5), (120, 50)])
def test_recent_photos_are_not_repeated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, count: int, history: int
) -> None:
    for index in range(count):
        (tmp_path / f"{index}.jpg").touch()
    monkeypatch.setattr(library_module, "read_dimensions", lambda _: LANDSCAPE)
    candidates: list[int] = []

    def choose(photos: list[Photo]) -> Photo:
        candidates.append(len(photos))
        return photos[-1]

    monkeypatch.setattr(library_module.random, "choice", choose)
    library = scanned(tmp_path)
    shown = [library.pick("any") for _ in range(count * 2)]
    for index, photo in enumerate(shown):
        assert photo not in shown[max(0, index - history) : index]
    assert candidates[-1] == count - history


def test_history_is_shared_between_filters(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg", LANDSCAPE)
    add_photo(tmp_path / "b.jpg", LANDSCAPE)
    library = scanned(tmp_path)
    for _ in range(30):
        assert library.pick("any") != library.pick("landscape")


def test_other_orientation_does_not_erase_history(tmp_path: Path) -> None:
    """Ramka pionowa nie dostaje powtórek przez to, że pozioma zmienia zdjęcia częściej."""
    for index in range(4):
        add_photo(tmp_path / f"p{index}.jpg", PORTRAIT)
        add_photo(tmp_path / f"l{index}.jpg", LANDSCAPE)
    library = scanned(tmp_path)
    previous = None
    for _ in range(40):
        current = library.pick("portrait")
        assert current != previous
        previous = current
        for _ in range(10):
            library.pick("landscape")


# Usuwanie z indeksu


def remove_file(path: Path) -> None:
    path.unlink()


def damage_file(path: Path) -> None:
    path.write_bytes(path.read_bytes()[:-50])


@pytest.mark.parametrize("break_file", [remove_file, damage_file])
def test_removed_photo_is_not_picked(tmp_path: Path, break_file: Callable[[Path], None]) -> None:
    add_photo(tmp_path / "ok.jpg")
    broken = add_photo(tmp_path / "broken.jpg")
    library = scanned(tmp_path)
    break_file(broken)

    photo = next(p for p in iter(lambda: library.pick("any"), None) if p.path == broken)
    library.remove(photo)
    library.remove(photo)  # dwa żądania mogą trafić na ten sam plik
    assert library.stats().photos == 1
    assert picked(library) == {"ok.jpg"}


def test_remove_does_not_drop_newer_version(tmp_path: Path) -> None:
    path = add_photo(tmp_path / "a.jpg")
    library = scanned(tmp_path)
    old = library.pick("any")
    assert old
    os.utime(path, ns=(1, 1))
    library.scan()
    library.remove(old)
    assert library.stats().photos == 1


def test_removing_last_photo_leaves_empty_index(tmp_path: Path) -> None:
    add_photo(tmp_path / "a.jpg")
    library = scanned(tmp_path)
    photo = library.pick("any")
    assert photo
    library.remove(photo)
    assert library.pick("any") is None
