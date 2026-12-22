"""Indeks zdjęć w pamięci: skanowanie katalogu, filtr orientacji i losowanie bez powtórek."""

import logging
import os
import random
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from app.config import Orientation
from app.imaging import UnreadableImageError, read_dimensions

logger = logging.getLogger(__name__)

EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp"})
MAX_HISTORY = 50

# (mtime w ns, rozmiar pliku): po tym skan poznaje, że plik się nie zmienił.
Version = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Photo:
    path: Path
    mtime_ns: int
    file_size: int
    width: int
    height: int

    @property
    def version(self) -> Version:
        return self.mtime_ns, self.file_size

    def matches(self, orientation: Orientation) -> bool:
        if orientation == "landscape":
            return self.width > self.height
        if orientation == "portrait":
            return self.width < self.height
        return True


@dataclass(frozen=True, slots=True)
class Stats:
    photos: int
    landscape: int
    portrait: int
    scanning: bool


class Library:
    """`scan()` wywołuje jeden wątek w tle, pozostałe metody dowolne wątki."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._photos: dict[Path, Photo] = {}
        # Słownik jako zbiór z kolejnością: ostatnio pokazane zdjęcie jest na końcu.
        self._shown: dict[Path, None] = {}
        # Od początku True, żeby żądanie sprzed startu wątku nie dostało "brak zdjęć".
        self._scanning = True
        # Pliki z błędnym nagłówkiem. Używa ich tylko wątek skanujący.
        self._rejected: dict[Path, Version] = {}

    def pick(self, orientation: Orientation) -> Photo | None:
        with self._lock:
            matching = {p.path: p for p in self._photos.values() if p.matches(orientation)}
            if not matching:
                return None
            history = min(MAX_HISTORY, len(matching) // 2)
            recent = set(
                islice((path for path in reversed(self._shown) if path in matching), history)
            )
            photo = random.choice([p for path, p in matching.items() if path not in recent])
            self._shown.pop(photo.path, None)
            self._shown[photo.path] = None
            return photo

    def remove(self, photo: Photo) -> None:
        """Usuwa nieczytelne zdjęcie, chyba że skan zdążył wczytać jego nowszą wersję."""
        with self._lock:
            if self._photos.get(photo.path) == photo:
                del self._photos[photo.path]
                self._shown.pop(photo.path, None)

    def stats(self) -> Stats:
        with self._lock:
            photos = self._photos.values()
            return Stats(
                photos=len(photos),
                landscape=sum(p.matches("landscape") for p in photos),
                portrait=sum(p.matches("portrait") for p in photos),
                scanning=self._scanning,
            )

    def scan(self) -> None:
        with self._lock:
            self._scanning = True
            previous = dict(self._photos)
        try:
            self._scan(previous)
        finally:
            with self._lock:
                self._scanning = False

    def _scan(self, previous: dict[Path, Photo]) -> None:
        found: dict[Path, Photo] = {}
        rejected: dict[Path, Version] = {}
        unavailable: list[Path] = []

        for entry in self._walk(unavailable):
            path = Path(entry.path)
            try:
                stat = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            except OSError as error:
                logger.warning("Nie można odczytać %s: %s", path, error)
                unavailable.append(path)
                continue

            version = (stat.st_mtime_ns, stat.st_size)
            photo = previous.get(path)
            if photo is None or photo.version != version:
                if self._rejected.get(path) == version:
                    rejected[path] = version
                    continue
                try:
                    photo = Photo(path, *version, *read_dimensions(path))
                except UnreadableImageError as error:
                    logger.warning("Pominięto plik: %s", error)
                    if not _is_io_error(error):
                        rejected[path] = version
                    continue
            found[path] = photo
            if not previous:
                with self._lock:
                    self._photos[path] = photo

        if self._root in unavailable or (previous and not found and not rejected):
            logger.warning("Katalog %s jest niedostępny lub pusty, indeks bez zmian", self._root)
            return

        self._rejected = rejected
        if previous:
            for path, photo in previous.items():
                if any(path.is_relative_to(missing) for missing in unavailable):
                    found.setdefault(path, photo)
            with self._lock:
                self._photos = found
                self._shown = {path: None for path in self._shown if path in found}
        logger.info("Skan zakończony, zdjęć: %d", len(found))

    def _walk(self, unavailable: list[Path]) -> Iterator[os.DirEntry[str]]:
        """Pliki o znanych rozszerzeniach. Katalogi, których nie dało się odczytać, dopisuje."""
        pending = [self._root]
        while pending:
            directory = pending.pop()
            try:
                with os.scandir(directory) as entries:
                    children = list(entries)
            except OSError as error:
                logger.warning("Nie można odczytać katalogu %s: %s", directory, error)
                unavailable.append(directory)
                continue
            for entry in children:
                if entry.name.startswith(".") or entry.name == "@eaDir":
                    continue
                try:
                    is_directory = entry.is_dir(follow_symlinks=False)
                    is_file = entry.is_file(follow_symlinks=False)
                except OSError as error:
                    # Część dysków sieciowych nie podaje typu wpisu bez osobnego zapytania.
                    logger.warning("Nie można odczytać %s: %s", entry.path, error)
                    unavailable.append(Path(entry.path))
                    continue
                if is_directory:
                    pending.append(Path(entry.path))
                elif is_file and os.path.splitext(entry.name)[1].lower() in EXTENSIONS:
                    yield entry


def _is_io_error(error: UnreadableImageError) -> bool:
    """Błąd dysku lub uprawnień ma `errno`. Błędy Pillow o treści pliku go nie mają."""
    return isinstance(error.__cause__, OSError) and error.__cause__.errno is not None
