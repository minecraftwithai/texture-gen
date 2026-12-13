"""Tileable noise and quantile level mapping (SPEC-005)."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from texture_gen.core.generators.noise import fbm, to_levels, tone_weights, value_noise, worley
from texture_gen.core.validation import tiling_score

STONE = ("#4a4a50", "#616167", "#79797e", "#8f8f93", "#a7a7aa")


def _as_image(values: np.ndarray, levels: int = 5) -> np.ndarray:
    """Gray image with ``levels`` tones, to measure tiling with the official metric."""
    idx = np.minimum((values * levels).astype(int), levels - 1)
    rgb = np.array([[int(h[i : i + 2], 16) for i in (1, 3, 5)] for h in STONE], dtype=np.uint8)
    img = np.full((*values.shape, 4), 255, dtype=np.uint8)
    img[..., :3] = rgb[idx]
    return img


NOISES = {
    "value": lambda size, rng: value_noise(size, 4, rng),
    "fbm": lambda size, rng: fbm(size, 4, 3, 0.5, rng),
    "worley": lambda size, rng: worley(size, 4, rng),
}


@pytest.mark.parametrize("name", sorted(NOISES))
@pytest.mark.parametrize("size", [16, 32, 64])
def test_noise_shape_and_range(name: str, size: int) -> None:
    values = NOISES[name](size, np.random.default_rng(0))
    assert values.shape == (size, size)
    assert values.min() >= 0.0
    assert values.max() <= 1.0


@pytest.mark.parametrize("name", sorted(NOISES))
def test_noise_is_deterministic(name: str) -> None:
    a = NOISES[name](16, np.random.default_rng(5))
    b = NOISES[name](16, np.random.default_rng(5))
    c = NOISES[name](16, np.random.default_rng(6))
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


@pytest.mark.parametrize("name", sorted(NOISES))
def test_noise_tiles(name: str) -> None:
    scores = [
        tiling_score(_as_image(NOISES[name](16, np.random.default_rng(seed)))) for seed in range(20)
    ]
    assert np.mean(scores) >= 0.95


def test_value_noise_with_one_cell_is_flat() -> None:
    values = value_noise(16, 1, np.random.default_rng(0))
    assert np.ptp(values) == 0


def test_fbm_caps_octaves_at_pixel_frequency() -> None:
    values = fbm(8, 4, 5, 0.5, np.random.default_rng(1))
    assert values.shape == (8, 8)


# --- to_levels -------------------------------------------------------------------------------
@settings(max_examples=40, deadline=None)
@given(
    st.integers(4, 32), st.lists(st.floats(0.05, 1.0), min_size=2, max_size=8), st.integers(0, 99)
)
def test_levels_follow_the_weights(size: int, weights: list[float], seed: int) -> None:
    values = np.random.default_rng(seed).random((size, size))
    levels = to_levels(values, weights)
    assert levels.shape == values.shape
    counts = np.bincount(levels.ravel(), minlength=len(weights))
    expected = np.array(weights) / sum(weights) * size * size
    assert np.all(np.abs(counts - expected) <= 1)


def test_levels_preserve_order() -> None:
    values = np.random.default_rng(0).random((8, 8))
    levels = to_levels(values, [1, 1, 1, 1])
    order = np.argsort(values.ravel())
    assert np.all(np.diff(levels.ravel()[order]) >= 0)


def test_level_ties_are_deterministic() -> None:
    values = np.zeros((4, 4))
    levels = to_levels(values, [1, 1])
    assert levels.ravel().tolist() == [0] * 8 + [1] * 8


def test_tone_weights() -> None:
    assert tone_weights(5) == pytest.approx([0.08, 0.22, 0.40, 0.22, 0.08])
    assert tone_weights(4) == pytest.approx([1 / 8, 3 / 8, 3 / 8, 1 / 8])
    assert tone_weights(2) == pytest.approx([0.5, 0.5])
    for k in range(2, 9):
        w = tone_weights(k)
        assert sum(w) == pytest.approx(1.0)
        assert max(w) == w[(k - 1) // 2]
