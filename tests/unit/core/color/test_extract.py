import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from helpers.color import hue_deg, hue_distance, lightness, rgb_set
from texture_gen.core.color.extract import extract_palette
from texture_gen.errors import ReferenceImageError


def _noisy_two_material_image(seed: int = 7) -> np.ndarray:
    """Left half: grey stone tones; right half: cyan gem tones; noise on top; a few clear pixels."""
    rng = np.random.default_rng(seed)
    img = np.zeros((32, 32, 4), dtype=np.uint8)
    greys = np.array([[70, 70, 75], [110, 110, 115], [150, 150, 155]])
    cyans = np.array([[30, 110, 105], [63, 212, 200], [140, 240, 230]])
    left = greys[rng.integers(0, 3, size=(32, 16))]
    right = cyans[rng.integers(0, 3, size=(32, 16))]
    rgb = np.concatenate([left, right], axis=1) + rng.integers(-6, 7, size=(32, 32, 3))
    img[..., :3] = np.clip(rgb, 0, 255)
    img[..., 3] = 255
    img[0, :4, 3] = 0
    return img


# --- CA5 -------------------------------------------------------------------------------------
def test_at_most_max_colors_and_deterministic() -> None:
    img = _noisy_two_material_image()
    first = extract_palette(img, 6)
    second = extract_palette(img.copy(), 6)
    assert len(first.colors) <= 6
    assert first == second


@settings(max_examples=30, deadline=None)
@given(
    arrays(np.uint8, st.tuples(st.integers(1, 10), st.integers(1, 10), st.just(4))),
    st.integers(2, 8),
)
def test_never_more_than_max_colors(img: np.ndarray, max_colors: int) -> None:
    img[0, 0, 3] = 255  # at least one opaque pixel
    palette = extract_palette(img, max_colors)
    assert 1 <= len(palette.colors) <= max_colors


def test_few_unique_colors_are_returned_exactly() -> None:
    img = np.zeros((2, 2, 4), dtype=np.uint8)
    img[..., 3] = 255
    img[0, 0, :3] = (200, 40, 40)
    img[1, 1, :3] = (40, 40, 200)
    palette = extract_palette(img, 6)
    assert rgb_set(palette.colors) == {(200, 40, 40), (40, 40, 200), (0, 0, 0)}


def test_ignores_pixels_below_alpha_threshold() -> None:
    img = np.zeros((1, 3, 4), dtype=np.uint8)
    img[0, 0] = (200, 40, 40, 255)
    img[0, 1] = (40, 200, 40, 127)
    img[0, 2] = (40, 40, 200, 128)
    assert rgb_set(extract_palette(img, 6).colors) == {(200, 40, 40), (40, 40, 200)}


def test_groups_by_hue_into_ramps_sorted_dark_to_light() -> None:
    palette = extract_palette(_noisy_two_material_image(), 6)
    assert len(palette.ramps) == 2
    for ramp in palette.ramps:
        ls = [lightness(c) for c in ramp]
        assert ls == sorted(ls)
    chromatic = [r for r in palette.ramps if hue_distance(hue_deg(r[-1]), 190.0) < 40.0]
    assert len(chromatic) == 1


def test_fully_transparent_image_raises() -> None:
    img = np.zeros((4, 4, 4), dtype=np.uint8)
    with pytest.raises(ReferenceImageError, match="opaque"):
        extract_palette(img, 6)


def test_max_colors_must_be_positive() -> None:
    with pytest.raises(ValueError, match="max_colors"):
        extract_palette(_noisy_two_material_image(), 0)
