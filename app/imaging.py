"""Odczyt wymiarów i skalowanie zdjęć. Czyste funkcje, bez wiedzy o HTTP."""

import io
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from PIL import ExifTags, Image

FORMATS = ("JPEG", "PNG", "WEBP")

TRANSPOSE_BY_ORIENTATION = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}

ICC_COLOR_SPACE = {"RGB": b"RGB ", "L": b"GRAY"}


class UnreadableImageError(Exception):
    """Pliku nie da się odczytać: zniknął, jest uszkodzony albo nie jest obsługiwanym obrazem."""


def read_dimensions(path: Path) -> tuple[int, int]:
    """Szerokość i wysokość po obrocie z EXIF. Czyta tylko nagłówek pliku."""
    with _open(path) as image:
        return _swap_if_rotated(image.size, _orientation(image))


def fit_size(size: tuple[int, int], width: int | None, height: int | None) -> tuple[int, int]:
    """Największy rozmiar o tych samych proporcjach w prostokącie, bez powiększania."""
    scale = min(
        1.0,
        width / size[0] if width else 1.0,
        height / size[1] if height else 1.0,
    )
    return max(1, round(size[0] * scale)), max(1, round(size[1] * scale))


def render_jpeg(path: Path, width: int | None, height: int | None, quality: int) -> bytes:
    """Zdjęcie jako JPEG baseline, obrócone według EXIF i mieszczące się w prostokącie."""
    with _open(path) as source:
        orientation = _orientation(source)
        icc_profile = source.info.get("icc_profile")
        # Obrót jest na końcu, więc rozmiar docelowy liczymy w układzie pliku.
        target = fit_size(source.size, *_swap_if_rotated((width, height), orientation))

        # draft() musi być przed pierwszym dekodowaniem, inaczej nie zmniejszy zużycia pamięci.
        draft = source.draft(None, (2 * target[0], 2 * target[1]))
        box = draft[1] if draft else None

        image = _flatten(source)
        if image.size != target:
            image = image.resize(target, Image.Resampling.LANCZOS, box=box)
        if image.mode not in ICC_COLOR_SPACE:
            image = image.convert("RGB")
        if orientation in TRANSPOSE_BY_ORIENTATION:
            image = image.transpose(TRANSPOSE_BY_ORIENTATION[orientation])

        # Bez tego Pillow przepisuje do wyniku komentarz z pliku źródłowego.
        image.info = {}
        output = io.BytesIO()
        image.save(
            output,
            "JPEG",
            quality=quality,
            icc_profile=_matching_profile(icc_profile, image.mode),
        )
        return output.getvalue()


@contextmanager
def _open(path: Path) -> Iterator[Image.Image]:
    try:
        with Image.open(path, formats=FORMATS) as image:
            yield image
    # Pillow zgłasza uszkodzone pliki wyjątkami różnych typów, zależnie od formatu.
    except (OSError, SyntaxError, ValueError, struct.error, Image.DecompressionBombError) as error:
        raise UnreadableImageError(f"{path}: {error}") from error


def _orientation(image: Image.Image) -> int:
    try:
        # Metoda z klasy bazowej, bo wersja dla PNG bez EXIF dekoduje cały obraz.
        orientation = Image.Image.getexif(image).get(ExifTags.Base.Orientation, 1)
    except Exception:
        # Uszkodzony EXIF nie jest powodem, żeby odrzucić dobre zdjęcie.
        return 1
    return orientation if orientation in TRANSPOSE_BY_ORIENTATION else 1


def _swap_if_rotated[T](size: tuple[T, T], orientation: int) -> tuple[T, T]:
    return (size[1], size[0]) if orientation >= 5 else size


def _flatten(image: Image.Image) -> Image.Image:
    """Czarne tło pod przezroczystością i tryb, który da się płynnie skalować."""
    if image.has_transparency_data:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size)
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    if image.mode.startswith("I;16"):
        # Samo convert("L") obcina wartości powyżej 255, więc obraz byłby biały.
        return image.point(lambda value: value * (1 / 256)).convert("L")
    if image.mode == "1":
        return image.convert("L")
    if image.mode == "P":
        return image.convert("RGB")
    return image


def _matching_profile(profile: bytes | None, mode: str) -> bytes | None:
    """Profil innej przestrzeni barw (np. CMYK po zamianie na RGB) zepsułby kolory."""
    if profile and profile[16:20] == ICC_COLOR_SPACE[mode]:
        return profile
    return None
