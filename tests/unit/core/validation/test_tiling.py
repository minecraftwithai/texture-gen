import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from fixtures.images import periodic_noise_block, rgba_of, smooth_noise_block, solid
from texture_gen.core.color.presets import get_preset
from texture_gen.core.validation import tiling_score
from texture_gen.core.validation.thresholds import SEAMLESS_MIN

STONE = tuple(c.to_hex() for c in get_preset("vanilla_stone").colors)
SEEDS = range(20)


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("size", [16, 32])
def test_periodic_noise_scores_high_on_average(size: int) -> None:
    scores = [tiling_score(periodic_noise_block(STONE, size, seed=s)) for s in SEEDS]
    assert np.mean(scores) >= 0.95


@pytest.mark.parametrize("size", [16, 32])
def test_non_periodic_noise_scores_low_on_average(size: int) -> None:
    scores = [tiling_score(smooth_noise_block(STONE, size, seed=s)) for s in SEEDS]
    assert np.mean(scores) <= 0.7


def test_uniform_texture_is_seamless() -> None:
    assert tiling_score(solid(16, 16, (90, 90, 90))) == 1.0


def test_hard_seam_on_one_axis_is_caught() -> None:
    img = np.zeros((16, 16, 4), dtype=np.uint8)
    for x in range(16):
        img[:, x] = rgba_of(STONE[x * len(STONE) // 16])  # dark to light, left to right
    assert tiling_score(img) < 0.5  # rows are identical: only the left/right seam shows


def test_alpha_mismatch_across_the_seam_counts() -> None:
    img = solid(8, 8, (90, 90, 90))
    img[:, 0, 3] = 0  # left column transparent, right column opaque
    assert tiling_score(img) < SEAMLESS_MIN
    img[:, -1, 3] = 0  # now both sides transparent
    assert tiling_score(img) == 1.0


@settings(max_examples=60, deadline=None)
@given(arrays(np.uint8, st.tuples(st.integers(2, 16), st.integers(2, 16), st.just(4))))
def test_score_is_a_ratio(img: np.ndarray) -> None:
    assert 0.0 <= tiling_score(img) <= 1.0
