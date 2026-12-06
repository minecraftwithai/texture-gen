from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays
from PIL import Image

from fixtures.images import red_circle_on_white, solid
from texture_gen.errors import ExportError, ReferenceImageError
from texture_gen.infra import image_io
from texture_gen.infra.image_io import load_image, save_png

EXIF_ORIENTATION = 0x0112
ROTATE_90_CW = 6


# --- CA3 -------------------------------------------------------------------------------------
def test_jpeg_without_alpha_loads_as_opaque_rgba(tmp_path: Path) -> None:
    path = tmp_path / "ref.jpg"
    Image.fromarray(red_circle_on_white(32)[..., :3]).save(path, quality=95)
    img = load_image(path)
    assert img.shape == (32, 32, 4)
    assert img.dtype == np.uint8
    assert np.all(img[..., 3] == 255)


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_png_and_webp_load(tmp_path: Path, fmt: str) -> None:
    path = tmp_path / f"ref.{fmt.lower()}"
    Image.fromarray(solid(4, 6, (10, 20, 30))).save(path, format=fmt, lossless=True)
    img = load_image(path)
    assert img.shape == (4, 6, 4)
    np.testing.assert_array_equal(img[0, 0], (10, 20, 30, 255))


def test_palette_png_with_transparency_keeps_alpha(tmp_path: Path) -> None:
    path = tmp_path / "pal.png"
    rgba = solid(2, 2, (200, 30, 40))
    rgba[0, 0] = (0, 0, 0, 0)
    Image.fromarray(rgba).convert("P").save(path, transparency=0)
    assert load_image(path)[..., 3].min() == 0


def test_exif_orientation_is_applied(tmp_path: Path) -> None:
    path = tmp_path / "rotated.jpg"
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = ROTATE_90_CW
    Image.fromarray(solid(2, 4, (90, 90, 90))[..., :3]).save(path, exif=exif)
    assert load_image(path).shape == (4, 2, 4)


# --- CA4 -------------------------------------------------------------------------------------
def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ReferenceImageError, match="not found"):
        load_image(tmp_path / "nope.png")


def test_directory_instead_of_file(tmp_path: Path) -> None:
    with pytest.raises(ReferenceImageError, match="not a file"):
        load_image(tmp_path)


def test_corrupted_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"garbage" * 20)
    with pytest.raises(ReferenceImageError, match="corrupted"):
        load_image(path)


def test_truncated_png(tmp_path: Path) -> None:
    path = tmp_path / "truncated.png"
    Image.fromarray(red_circle_on_white(64)).save(path)
    path.write_bytes(path.read_bytes()[:200])
    with pytest.raises(ReferenceImageError, match="cannot be decoded"):
        load_image(path)


def test_unsupported_format(tmp_path: Path) -> None:
    path = tmp_path / "ref.bmp"
    Image.fromarray(solid(4, 4, (1, 2, 3))).save(path)
    with pytest.raises(ReferenceImageError, match="PNG, JPG or WebP"):
        load_image(path)


def test_image_too_large_in_pixels(tmp_path: Path) -> None:
    path = tmp_path / "wide.png"
    Image.new("L", (4097, 1)).save(path)
    with pytest.raises(ReferenceImageError, match="4096"):
        load_image(path)


def test_decompression_bomb_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "bomb.png"
    Image.fromarray(red_circle_on_white(16)).save(path)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)  # 256 px > 2x the limit
    with pytest.raises(ReferenceImageError, match="too large to decode"):
        load_image(path)


def test_file_too_large_in_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "ref.png"
    Image.fromarray(red_circle_on_white(64)).save(path)
    monkeypatch.setattr(image_io, "MAX_FILE_BYTES", 10)
    with pytest.raises(ReferenceImageError, match="MB"):
        load_image(path)


# --- CA5 -------------------------------------------------------------------------------------
@settings(max_examples=25, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(arrays(np.uint8, st.tuples(st.integers(1, 16), st.integers(1, 16), st.just(4))))
def test_save_then_load_is_exact(tmp_path: Path, img: np.ndarray) -> None:
    path = tmp_path / "out.png"
    save_png(img, path)
    np.testing.assert_array_equal(load_image(path), img)


def test_save_png_has_no_metadata_and_creates_folders(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "out.png"
    save_png(red_circle_on_white(16), path)
    with Image.open(path) as stored:
        assert stored.mode == "RGBA"
        assert "icc_profile" not in stored.info
        assert "exif" not in stored.info


@pytest.mark.parametrize(
    "bad",
    [
        np.zeros((4, 4, 3), dtype=np.uint8),
        np.zeros((4, 4, 4), dtype=np.float32),
        np.zeros((4, 4), dtype=np.uint8),
    ],
)
def test_save_png_rejects_invalid_arrays(tmp_path: Path, bad: np.ndarray) -> None:
    with pytest.raises(ValueError, match=r"\(H, W, 4\) uint8"):
        save_png(bad, tmp_path / "out.png")


def test_save_png_write_failure(tmp_path: Path) -> None:
    target = tmp_path / "taken"
    target.mkdir()
    with pytest.raises(ExportError, match="taken"):
        save_png(red_circle_on_white(8), target)
