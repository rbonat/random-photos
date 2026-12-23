import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageCms, ImageFile

from app.imaging import UnreadableImageError, crop_size, fit_size, read_dimensions, render_jpeg

ORIENTATION_TAG = 0x0112
GPS_IFD_TAG = 0x8825

RED, GREEN, BLUE, WHITE = (220, 20, 20), (20, 200, 20), (20, 20, 220), (240, 240, 240)

# Przekształcenie obrazu widocznego w taki, jaki aparat zapisuje przy danej wartości EXIF.
STORED_AS = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_90,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_270,
}


def exif_with(orientation: int) -> Image.Exif:
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = orientation
    return exif


def save_photo(path: Path, size: tuple[int, int], **options: Any) -> Path:
    Image.new("RGB", size, RED).save(path, **options)
    return path


def quadrants(size: tuple[int, int]) -> Image.Image:
    """Każdy róg w innym kolorze, więc widać każdy błędny obrót i odbicie."""
    width, height = size
    image = Image.new("RGB", size, WHITE)
    image.paste(RED, (0, 0, width // 2, height // 2))
    image.paste(GREEN, (width // 2, 0, width, height // 2))
    image.paste(BLUE, (0, height // 2, width // 2, height))
    return image


def render(path: Path, width: int | None = None, height: int | None = None) -> Image.Image:
    image = Image.open(io.BytesIO(render_jpeg(path, width, height, 85)))
    image.load()
    return image


def assert_close(actual: Any, expected: tuple[int, ...], tolerance: int = 12) -> None:
    assert all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=True)), actual


@pytest.fixture
def decoded_sizes(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int]]:
    """Rozmiary, w jakich Pillow naprawdę zdekodował pliki źródłowe."""
    sizes: list[tuple[int, int]] = []
    original = ImageFile.ImageFile.load

    def spy(self: ImageFile.ImageFile) -> Any:
        pending = bool(self.tile)
        result = original(self)
        if pending:
            sizes.append(self.size)
        return result

    monkeypatch.setattr(ImageFile.ImageFile, "load", spy)
    return sizes


@pytest.mark.parametrize(
    ("size", "width", "height", "expected"),
    [
        ((6000, 4000), 800, 1280, (800, 533)),
        ((4000, 6000), 1280, 800, (533, 800)),
        ((6000, 4000), 1200, None, (1200, 800)),
        ((6000, 4000), None, 1000, (1500, 1000)),
        ((6000, 4000), None, None, (6000, 4000)),
        ((640, 480), 1280, 800, (640, 480)),
        ((640, 480), 4096, None, (640, 480)),
        ((640, 480), 640, 480, (640, 480)),
        ((10000, 10), 16, None, (16, 1)),
    ],
)
def test_fit_size(
    size: tuple[int, int], width: int | None, height: int | None, expected: tuple[int, int]
) -> None:
    assert fit_size(size, width, height) == expected


@pytest.mark.parametrize(
    ("size", "width", "height", "crop", "kept", "result"),
    [
        ((6000, 4000), 1280, 800, 0, (6000, 4000), (1200, 800)),
        ((6000, 4000), 1280, 800, 10, (6000, 3750), (1280, 800)),
        ((4000, 3000), 1280, 800, 10, (4000, 2700), (1185, 800)),
        ((4000, 2000), 1280, 800, 50, (3200, 2000), (1280, 800)),
        ((4000, 2500), 1280, 800, 10, (4000, 2500), (1280, 800)),
        # Bez obu wymiarów nie ma do czego dopasować.
        ((6000, 4000), 1280, None, 10, (6000, 4000), (1280, 853)),
        ((6000, 4000), None, 800, 10, (6000, 4000), (1200, 800)),
        # Mieści się bez zmniejszania.
        ((640, 480), 1280, 800, 50, (640, 480), (640, 480)),
        # Wystarczy przyciąć do szerokości prostokąta, wysokość i tak nie urośnie.
        ((1000, 500), 900, 800, 50, (900, 500), (900, 500)),
    ],
)
def test_crop_size(
    size: tuple[int, int],
    width: int | None,
    height: int | None,
    crop: int,
    kept: tuple[int, int],
    result: tuple[int, int],
) -> None:
    actual = crop_size(size, width, height, crop)
    assert actual == pytest.approx(kept)
    assert fit_size(actual, width, height) == result


@pytest.mark.parametrize("scale", [1, 8])
@pytest.mark.parametrize("orientation", range(1, 9))
def test_crop_is_centered(tmp_path: Path, orientation: int, scale: int) -> None:
    """Pasy po 10% z lewej i prawej znikają, a środek zostaje na miejscu."""
    width, height = 400 * scale, 240 * scale
    visible = quadrants((width, height))
    visible.paste((0, 0, 0), (0, 0, width // 10, height))
    visible.paste((0, 0, 0), (width - width // 10, 0, width, height))
    stored = visible.transpose(STORED_AS[orientation]) if orientation > 1 else visible
    path = tmp_path / "a.jpg"
    stored.save(path, quality=95, subsampling=0, exif=exif_with(orientation))

    result = Image.open(io.BytesIO(render_jpeg(path, 320, 240, 95, 20)))
    assert result.size == (320, 240)
    assert_close(result.getpixel((3, 60)), RED, 25)
    assert_close(result.getpixel((316, 60)), GREEN, 25)
    assert_close(result.getpixel((150, 180)), BLUE, 25)
    assert_close(result.getpixel((169, 180)), WHITE, 25)


def test_crop_keeps_reduced_decoding(tmp_path: Path, decoded_sizes: list[tuple[int, int]]) -> None:
    path = save_photo(tmp_path / "a.jpg", (6000, 4000))
    assert Image.open(io.BytesIO(render_jpeg(path, 1280, 800, 85, 10))).size == (1280, 800)
    assert decoded_sizes == [(3000, 2000)]


def test_crop_of_odd_sizes(tmp_path: Path) -> None:
    """Błędy zaokrągleń nie mogą dać prostokąta większego od obrazu."""
    for size in ((1603, 1201), (997, 1511), (1001, 333)):
        path = save_photo(tmp_path / "a.jpg", size)
        for width, height in ((200, 131), (131, 200), (317, 317), (900, 800)):
            for crop in (0, 7, 50):
                result = Image.open(io.BytesIO(render_jpeg(path, width, height, 85, crop)))
                assert result.width <= width and result.height <= height


def test_large_jpeg_is_decoded_at_reduced_scale(
    tmp_path: Path, decoded_sizes: list[tuple[int, int]]
) -> None:
    path = save_photo(tmp_path / "a.jpg", (6000, 4000))
    result = render_jpeg(path, 800, 1280, 85)
    assert decoded_sizes == [(3000, 2000)]
    assert Image.open(io.BytesIO(result)).size == (800, 533)


def test_acceptance_rotated_photo(tmp_path: Path) -> None:
    path = save_photo(tmp_path / "a.jpg", (6000, 4000), exif=exif_with(6))
    assert render(path, 1280, 800).size == (533, 800)


@pytest.mark.parametrize(
    ("width", "height", "expected"),
    [(300, None, (300, 200)), (None, 100, (150, 100)), (None, None, (600, 400))],
)
def test_render_with_missing_dimensions(
    tmp_path: Path, width: int | None, height: int | None, expected: tuple[int, int]
) -> None:
    path = save_photo(tmp_path / "a.jpg", (600, 400))
    assert render(path, width, height).size == expected


def test_small_photo_is_not_enlarged(tmp_path: Path) -> None:
    path = save_photo(tmp_path / "a.jpg", (100, 60))
    assert render(path, 1280, 800).size == (100, 60)


def test_whole_photo_stays_in_frame(tmp_path: Path) -> None:
    """Wymiar niepodzielny przez skalę draft() nie może uciąć ani przesunąć krawędzi."""
    path = tmp_path / "a.jpg"
    quadrants((1603, 1201)).save(path, quality=95, subsampling=0)
    result = render(path, 200, 200)
    assert result.size == (200, 150)
    assert_close(result.getpixel((95, 70)), RED)
    assert_close(result.getpixel((104, 70)), GREEN)
    assert_close(result.getpixel((95, 79)), BLUE)
    assert_close(result.getpixel((199, 149)), WHITE)


@pytest.mark.parametrize("box", [None, 100])
@pytest.mark.parametrize("orientation", range(1, 9))
def test_exif_orientation(tmp_path: Path, orientation: int, box: int | None) -> None:
    visible = quadrants((400, 240))
    stored = visible.transpose(STORED_AS[orientation]) if orientation > 1 else visible
    path = tmp_path / "a.jpg"
    stored.save(path, quality=95, exif=exif_with(orientation))

    assert read_dimensions(path) == (400, 240)
    result = render(path, box, box)
    width, height = result.size
    assert (width, height) == ((100, 60) if box else (400, 240))
    assert_close(result.getpixel((width // 4, height // 4)), RED)
    assert_close(result.getpixel((width * 3 // 4, height // 4)), GREEN)
    assert_close(result.getpixel((width // 4, height * 3 // 4)), BLUE)
    assert_close(result.getpixel((width * 3 // 4, height * 3 // 4)), WHITE)


@pytest.mark.parametrize("orientation", [0, 9])
def test_invalid_orientation_is_ignored(tmp_path: Path, orientation: int) -> None:
    path = save_photo(tmp_path / "a.jpg", (60, 40), exif=exif_with(orientation))
    assert read_dimensions(path) == (60, 40)
    assert render(path).size == (60, 40)


def test_damaged_exif_does_not_reject_photo(tmp_path: Path) -> None:
    path = save_photo(tmp_path / "a.jpg", (60, 40), exif=b"Exif\x00\x00garbage")
    assert read_dimensions(path) == (60, 40)
    assert render(path).size == (60, 40)


@pytest.mark.parametrize("name", ["a.jpg", "a.png", "a.webp"])
def test_read_dimensions_does_not_decode(
    tmp_path: Path, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_photo(tmp_path / name, (60, 40))

    def fail(self: Image.Image) -> None:
        raise AssertionError("odczyt nagłówka zdekodował obraz")

    monkeypatch.setattr(Image.Image, "load", fail)
    monkeypatch.setattr(ImageFile.ImageFile, "load", fail)
    assert read_dimensions(path) == (60, 40)


@pytest.mark.parametrize("name", ["a.png", "a.webp"])
def test_transparency_gets_black_background(tmp_path: Path, name: str) -> None:
    image = Image.new("RGBA", (200, 100), (255, 255, 255, 0))
    image.paste((*RED, 255), (100, 0, 200, 100))
    image.save(tmp_path / name)
    result = render(tmp_path / name, 100)
    assert result.mode == "RGB"
    assert_close(result.getpixel((20, 25)), (0, 0, 0))
    assert_close(result.getpixel((80, 25)), RED)


def test_palette_png_with_transparent_color(tmp_path: Path) -> None:
    image = Image.new("P", (40, 40), 0)
    image.putpalette([*WHITE, *GREEN])
    image.paste(1, (20, 0, 40, 40))
    image.save(tmp_path / "a.png", transparency=0)
    result = render(tmp_path / "a.png")
    assert_close(result.getpixel((5, 20)), (0, 0, 0))
    assert_close(result.getpixel((35, 20)), GREEN)


def test_16_bit_gray_png_keeps_brightness(tmp_path: Path) -> None:
    Image.new("I;16", (40, 40), 128 * 256).save(tmp_path / "a.png")
    result = render(tmp_path / "a.png", 20)
    assert result.mode == "L"
    assert abs(result.getpixel((10, 10)) - 128) <= 2


def test_result_has_no_metadata(tmp_path: Path) -> None:
    exif = exif_with(6)
    exif[GPS_IFD_TAG] = {1: "N", 2: (52.0, 13.0, 0.0)}
    path = save_photo(
        tmp_path / "a.jpg",
        (60, 40),
        exif=exif,
        comment=b"prywatny komentarz",
        xmp=b"<x:xmpmeta>GPSLatitude</x:xmpmeta>",
    )
    assert b"prywatny" in path.read_bytes()

    for width in (None, 20):
        data = render_jpeg(path, width, None, 85)
        assert not Image.open(io.BytesIO(data)).getexif()
        for marker in (b"Exif", b"prywatny", b"GPSLatitude"):
            assert marker not in data


def test_result_is_baseline_jpeg(tmp_path: Path) -> None:
    path = save_photo(tmp_path / "a.jpg", (600, 400), progressive=True)
    data = render_jpeg(path, 300, None, 85)
    assert b"\xff\xc0" in data  # SOF0, czyli baseline
    assert "progressive" not in Image.open(io.BytesIO(data)).info


def test_icc_profile_is_kept(tmp_path: Path) -> None:
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    path = save_photo(tmp_path / "a.jpg", (600, 400), icc_profile=profile)
    assert render(path, 300).info["icc_profile"] == profile


def test_cmyk_becomes_rgb_without_cmyk_profile(tmp_path: Path) -> None:
    profile = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    profile[16:20] = b"CMYK"
    path = tmp_path / "a.jpg"
    Image.new("CMYK", (60, 40), (0, 255, 255, 0)).save(path, icc_profile=bytes(profile))
    result = render(path, 30)
    assert result.mode == "RGB"
    assert_close(result.getpixel((10, 10)), (255, 0, 0))
    assert "icc_profile" not in result.info


def test_quality_changes_size(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    Image.effect_noise((200, 200), 60).save(path)
    assert len(render_jpeg(path, None, None, 20)) < len(render_jpeg(path, None, None, 90))


def test_source_file_is_untouched(tmp_path: Path) -> None:
    path = save_photo(tmp_path / "a.jpg", (60, 40), exif=exif_with(6))
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    render_jpeg(path, 20, 20, 85)
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    assert list(tmp_path.iterdir()) == [path]


def test_unreadable_files(tmp_path: Path) -> None:
    garbage = tmp_path / "garbage.jpg"
    garbage.write_bytes(b"to nie jest obraz")
    for path in (garbage, tmp_path / "missing.jpg"):
        with pytest.raises(UnreadableImageError):
            read_dimensions(path)
        with pytest.raises(UnreadableImageError):
            render_jpeg(path, 100, 100, 85)


@pytest.mark.parametrize("name", ["a.jpg", "a.png", "a.webp"])
def test_truncated_file(tmp_path: Path, name: str) -> None:
    path = tmp_path / name
    Image.effect_noise((400, 400), 60).convert("RGB").save(path)
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    with pytest.raises(UnreadableImageError):
        render_jpeg(path, 100, 100, 85)


def test_decompression_bomb_is_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = save_photo(tmp_path / "a.jpg", (60, 40))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(UnreadableImageError):
        read_dimensions(path)
