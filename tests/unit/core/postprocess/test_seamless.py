import numpy as np
import pytest

from fixtures.images import smooth_noise_block
from helpers.color import opaque_rgb, rgb_set
from helpers.tiling import SEAMLESS_THRESHOLD, provisional_tiling_score
from texture_gen.core.color.presets import get_preset
from texture_gen.core.postprocess import make_seamless
from texture_gen.domain.color import Palette

STONE_PALETTE = get_preset("vanilla_stone")
STONE = tuple(c.to_hex() for c in STONE_PALETTE.colors)
SEEDS = range(20)


def test_fixture_has_visible_seams() -> None:
    scores = [provisional_tiling_score(smooth_noise_block(STONE, seed=s)) for s in SEEDS]
    assert np.mean(scores) < SEAMLESS_THRESHOLD


# --- CA3 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", SEEDS)
def test_wrap_blend_makes_noise_tile(seed: int) -> None:
    out = make_seamless(smooth_noise_block(STONE, seed=seed), "wrap_blend", STONE_PALETTE)
    assert provisional_tiling_score(out) >= SEAMLESS_THRESHOLD


@pytest.mark.parametrize("seed", SEEDS)
def test_mirror_fix_makes_noise_tile(seed: int) -> None:
    out = make_seamless(smooth_noise_block(STONE, seed=seed), "mirror_fix")
    assert provisional_tiling_score(out) >= SEAMLESS_THRESHOLD


@pytest.mark.parametrize("method", ["wrap_blend", "mirror_fix"])
@pytest.mark.parametrize("seed", range(5))
def test_no_colors_outside_the_palette(method: str, seed: int) -> None:
    img = smooth_noise_block(STONE, seed=seed)
    out = make_seamless(img, method, STONE_PALETTE)  # type: ignore[arg-type]
    assert out.shape == img.shape
    assert opaque_rgb(out) <= rgb_set(STONE_PALETTE.colors)
    assert set(np.unique(out[..., 3]).tolist()) <= {0, 255}


def test_mirror_fix_copies_first_column_and_row() -> None:
    out = make_seamless(smooth_noise_block(STONE, seed=1), "mirror_fix")
    np.testing.assert_array_equal(out[:, -1], out[:, 0])
    np.testing.assert_array_equal(out[-1], out[0])


def test_wrap_blend_keeps_an_already_uniform_texture() -> None:
    img = smooth_noise_block((STONE[2],), seed=0)
    np.testing.assert_array_equal(make_seamless(img, "wrap_blend", STONE_PALETTE), img)


def test_wrap_blend_needs_a_palette() -> None:
    with pytest.raises(ValueError, match="palette"):
        make_seamless(smooth_noise_block(STONE), "wrap_blend")


def test_unknown_method() -> None:
    with pytest.raises(ValueError, match="wrap_blend"):
        make_seamless(smooth_noise_block(STONE), "magic", STONE_PALETTE)  # type: ignore[arg-type]


def test_wrap_blend_alpha_stays_binary() -> None:
    img = smooth_noise_block(STONE, seed=2)
    img[3:6, 3:6] = 0
    out = make_seamless(img, "wrap_blend", Palette(ramps=STONE_PALETTE.ramps))
    assert set(np.unique(out[..., 3]).tolist()) <= {0, 255}
    assert np.all(out[out[..., 3] == 0] == 0)
