import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from helpers.color import opaque_rgb, rgb_set
from texture_gen.core.color.quantize import quantize, quantize_indices
from texture_gen.core.color.ramp import build_ramp
from texture_gen.domain.color import Color, Palette

PALETTE = Palette(
    ramps=(
        (Color("#2b2b30"), Color("#5a5a60"), Color("#9a9aa0")),
        (Color("#1f6f6a"), Color("#3fd4c8")),
    )
)

images = arrays(np.uint8, st.tuples(st.integers(1, 12), st.integers(1, 12), st.just(4)))


def _gradient(width: int = 32, height: int = 8) -> np.ndarray:
    """Horizontal rainbow-ish gradient, fully opaque, with a transparent last row."""
    x = np.linspace(0.0, 1.0, width)
    r = np.tile(x, (height, 1))
    g = np.tile(1.0 - x, (height, 1))
    b = np.tile(np.abs(0.5 - x) * 2.0, (height, 1))
    rgb = np.stack([r, g, b], axis=-1)
    img = np.concatenate([np.rint(rgb * 255.0), np.full((height, width, 1), 255.0)], axis=-1)
    img[-1, :, 3] = 0
    return img.astype(np.uint8)


# --- CA4 -------------------------------------------------------------------------------------
@given(images)
def test_quantize_never_leaves_the_palette(img: np.ndarray) -> None:
    out = quantize(img, PALETTE)
    assert out.shape == img.shape
    assert out.dtype == np.uint8
    assert opaque_rgb(out) <= rgb_set(PALETTE.colors)


@given(images)
def test_alpha_is_binary_with_threshold_128(img: np.ndarray) -> None:
    out = quantize(img, PALETTE)
    assert set(np.unique(out[..., 3]).tolist()) <= {0, 255}
    np.testing.assert_array_equal(out[..., 3] == 255, img[..., 3] >= 128)
    assert np.all(out[out[..., 3] == 0] == 0)


def test_indices_point_into_palette_colors_and_mark_transparent() -> None:
    img = np.array(
        [[[0x3F, 0xD4, 0xC8, 255], [0x2B, 0x2B, 0x30, 255], [10, 10, 10, 100]]], dtype=np.uint8
    )
    idx = quantize_indices(img, PALETTE)
    assert idx.dtype == np.int16
    colors = [c.to_hex() for c in PALETTE.colors]
    assert idx.tolist() == [[colors.index("#3fd4c8"), colors.index("#2b2b30"), -1]]


def test_exact_palette_colors_are_kept() -> None:
    rgb = np.array([[c.rgba for c in PALETTE.colors]], dtype=np.uint8)
    np.testing.assert_array_equal(quantize(rgb, PALETTE), rgb)


def test_quantize_is_idempotent() -> None:
    once = quantize(_gradient(), PALETTE)
    np.testing.assert_array_equal(quantize(once, PALETTE), once)


def test_dither_other_than_none_is_rejected() -> None:
    with pytest.raises(ValueError, match="dither"):
        quantize(_gradient(), PALETTE, dither="floyd")  # type: ignore[arg-type]


def test_golden_gradient_quantized(golden: object) -> None:
    ramp = tuple(build_ramp(Color("#3fd4c8"), steps=5))
    palette = Palette(ramps=(ramp, tuple(build_ramp(Color("#c0283a"), steps=4))))
    golden("color/gradient_quantized", quantize(_gradient(), palette))  # type: ignore[operator]
