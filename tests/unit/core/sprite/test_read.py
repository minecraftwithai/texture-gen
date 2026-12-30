"""Reading pixel art back at its real size (SPEC-025: CA1 to CA3)."""

import numpy as np
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from helpers.sprite import club, enlarged, pixels_of
from texture_gen.core.sprite import exact_scale, read_drawings, sprite_from_pixels
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError


def _wrong_pixels(read: RGBAImage, original: RGBAImage) -> float:
    """Share of the cells whose visibility or color is not the original one (JPEG-like slack)."""
    assert read.shape == original.shape
    far = np.abs(read.astype(int) - original.astype(int)).max(axis=-1) > 12
    return float(far.mean())


@pytest.mark.parametrize("scale", [1, 2, 7, 16])
def test_exact_enlargement_comes_back_the_same(scale: int) -> None:
    original = pixels_of(club())
    big = np.repeat(np.repeat(original, scale, axis=0), scale, axis=1)
    (drawing,) = read_drawings(big)
    assert np.array_equal(drawing.pixels, original)


@pytest.mark.parametrize("cell", [5.5, 9.37, 21.9])
@pytest.mark.parametrize(("uneven", "noise"), [(0.0, 0.0), (0.12, 3.0)])
def test_uneven_and_noisy_enlargement_is_measured(cell: float, uneven: float, noise: float) -> None:
    original = pixels_of(club())
    (drawing,) = read_drawings(enlarged(original, cell, uneven=uneven, noise=noise))
    assert _wrong_pixels(drawing.pixels, original) <= 0.01


@settings(max_examples=15, deadline=None)
@example(cell=19.875, seed=1)
@given(cell=st.floats(6.0, 24.0), seed=st.integers(0, 50))
def test_any_cell_size_keeps_the_drawing(cell: float, seed: int) -> None:
    original = pixels_of(club())
    big = enlarged(original, cell, uneven=0.08, noise=2.0, seed=seed)
    (drawing,) = read_drawings(big)
    assert _wrong_pixels(drawing.pixels, original) <= 0.02


def test_two_drawings_are_split_and_near_pieces_stay() -> None:
    whole = pixels_of(club())
    chip = np.zeros((whole.shape[0], whole.shape[1] + 3, 4), dtype=np.uint8)
    chip[:, 3:] = whole
    top = int(np.flatnonzero(whole[:, 10, 3])[0])
    chip[top - 5 : top - 2, 11:14] = whole[top, 10]  # a loose piece, close to the club
    left, right = enlarged(whole, 14.3), enlarged(chip, 14.3)
    gap = np.full((left.shape[0], 60, 4), 255, dtype=np.uint8)
    found = read_drawings(np.concatenate([left, gap, right], axis=1))
    assert len(found) == 2
    assert _wrong_pixels(found[0].pixels, whole) <= 0.01
    assert found[1].pixels.shape == whole.shape
    assert found[1].pixels[top - 5 : top - 2, 8:11, 3].all()


def test_far_plain_piece_uses_the_cells_of_the_club() -> None:
    whole = pixels_of(club())
    plain = np.zeros((*whole.shape[:2], 4), dtype=np.uint8)
    plain[2:8, 2:9] = whole[whole[..., 3] > 0][0]
    found = read_drawings(
        np.concatenate([enlarged(whole, 14.3), enlarged(plain, 14.3)], axis=1), colors=4
    )
    assert [drawing.pixels.shape[:2] for drawing in found] == [whole.shape[:2], (6, 7)]


def test_photo_is_refused_unless_pixels_is_given() -> None:
    ys, xs = np.mgrid[0:300, 0:300]
    inside = (xs - 150) ** 2 + (ys - 150) ** 2 < 120**2
    photo = np.full((300, 300, 4), 255, dtype=np.uint8)
    photo[inside, 0] = (60 + xs[inside] // 3).astype(np.uint8)
    photo[inside, 1] = (40 + ys[inside] // 3).astype(np.uint8)
    photo[inside, 2] = 60
    with pytest.raises(ReferenceImageError, match="analyze_reference"):
        read_drawings(photo)
    (drawing,) = read_drawings(photo, pixels=20)
    assert max(drawing.pixels.shape[:2]) == 20


def test_whole_keeps_the_background_of_a_block() -> None:
    block = np.full((16, 16, 4), 255, dtype=np.uint8)
    block[4:8, 4:8, :3] = (180, 40, 60)
    big = np.repeat(np.repeat(block, 10, axis=0), 10, axis=1)
    (drawing,) = read_drawings(big, whole=True)
    assert np.array_equal(drawing.pixels, block)


def test_empty_image_says_so() -> None:
    with pytest.raises(ReferenceImageError, match="nothing visible"):
        read_drawings(np.full((40, 40, 4), 255, dtype=np.uint8))


def test_exact_scale_of_noise_is_one() -> None:
    noise = np.random.default_rng(1).integers(0, 255, (30, 30, 4)).astype(np.uint8)
    assert exact_scale(noise) == 1


def test_sprite_legend_goes_from_dark_to_light() -> None:
    sprite = sprite_from_pixels("club", pixels_of(club()))
    assert [c.to_hex() for c in sprite.legend.values()] == [
        "#2a1618", "#6a3f2d", "#986242", "#d2bbb0",
    ]  # fmt: skip
    assert np.array_equal(pixels_of(sprite), pixels_of(club()))


def test_too_many_colors_for_a_legend() -> None:
    img = np.full((16, 16, 4), 255, dtype=np.uint8)
    img[..., 0] = np.arange(256).reshape(16, 16)
    with pytest.raises(ReferenceImageError, match="colors"):
        sprite_from_pixels("noise", img)
