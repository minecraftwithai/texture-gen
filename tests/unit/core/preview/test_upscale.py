"""upscale and tile_grid (SPEC-009): CA1 and output-size properties."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from fixtures.images import solid
from texture_gen.core.preview import CHECKER_DARK, CHECKER_LIGHT, tile_grid, upscale
from texture_gen.errors import GenerationError


def _blocks(img: np.ndarray, factor: int) -> np.ndarray:
    h, w = img.shape[0] // factor, img.shape[1] // factor
    return img.reshape(h, factor, w, factor, 4).transpose(0, 2, 1, 3, 4)


# --- CA1 -------------------------------------------------------------------------------------
@settings(max_examples=30, deadline=None)
@given(arrays(np.uint8, (16, 16, 4)))
def test_upscale_16_gives_uniform_16px_blocks(img: np.ndarray) -> None:
    out = upscale(img, 16)
    assert out.shape == (256, 256, 4)
    assert out.dtype == np.uint8
    blocks = _blocks(out, 16)
    assert np.all(blocks == blocks[:, :, :1, :1])


def test_upscale_keeps_opaque_colors_and_is_opaque() -> None:
    img = solid(2, 3, (12, 200, 99))
    out = upscale(img, 4)
    assert out.shape == (8, 12, 4)
    assert np.all(out == (12, 200, 99, 255))


def test_transparent_texels_show_a_one_texel_checker() -> None:
    img = np.zeros((2, 2, 4), dtype=np.uint8)
    out = upscale(img, 3)
    assert tuple(out[0, 0, :3]) == CHECKER_LIGHT
    assert tuple(out[0, 3, :3]) == CHECKER_DARK
    assert tuple(out[3, 0, :3]) == CHECKER_DARK
    assert tuple(out[3, 3, :3]) == CHECKER_LIGHT


def test_semi_transparent_texels_blend_with_the_checker() -> None:
    img = solid(1, 1, (0, 0, 0), alpha=128)
    out = upscale(img, 1)
    expected = np.rint(np.array(CHECKER_LIGHT) * 127 / 255)
    assert np.all(np.abs(out[0, 0, :3].astype(int) - expected) <= 1)


def test_checker_off_uses_the_dark_gray() -> None:
    out = upscale(np.zeros((2, 2, 4), dtype=np.uint8), 2, checker=False)
    assert np.all(out[..., :3] == CHECKER_DARK)


@pytest.mark.parametrize("factor", [0, -2])
def test_upscale_rejects_bad_factor(factor: int) -> None:
    with pytest.raises(GenerationError, match="factor"):
        upscale(solid(2, 2, (1, 2, 3)), factor)


def test_upscale_rejects_non_rgba() -> None:
    with pytest.raises(GenerationError, match="RGBA"):
        upscale(np.zeros((4, 4, 3), dtype=np.uint8), 2)


# --- tile_grid -------------------------------------------------------------------------------
@settings(max_examples=30, deadline=None)
@given(
    st.integers(1, 8), st.integers(1, 8), st.integers(1, 4), st.integers(1, 4), st.integers(0, 9)
)
def test_tile_grid_size(h: int, w: int, n: int, factor: int, seed: int) -> None:
    img = np.random.default_rng(seed).integers(0, 256, (h, w, 4), dtype=np.uint8)
    out = tile_grid(img, n, factor)
    assert out.shape == (n * h * factor, n * w * factor, 4)


def test_tile_grid_repeats_an_opaque_texture() -> None:
    rng = np.random.default_rng(1)
    img = rng.integers(0, 256, (5, 4, 4), dtype=np.uint8)
    img[..., 3] = 255
    out = tile_grid(img, 3, 2)
    one = upscale(img, 2)
    for i in range(3):
        for j in range(3):
            np.testing.assert_array_equal(out[i * 10 : (i + 1) * 10, j * 8 : (j + 1) * 8], one)


def test_tile_grid_rejects_bad_n() -> None:
    with pytest.raises(GenerationError, match="n"):
        tile_grid(solid(2, 2, (1, 2, 3)), 0)
