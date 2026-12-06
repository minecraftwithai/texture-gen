import numpy as np
import pytest

from fixtures.images import gem_item, rgba_of
from texture_gen.core.color.presets import get_preset
from texture_gen.core.postprocess import apply_light, outline, silhouette_edge
from texture_gen.domain.color import Palette
from texture_gen.domain.types import LightDirection

STONE = tuple(c.to_hex() for c in get_preset("vanilla_stone").colors)
DIAMOND = tuple(c.to_hex() for c in get_preset("vanilla_diamond").colors)
PALETTE = Palette(
    ramps=(get_preset("vanilla_stone").ramps[0], get_preset("vanilla_diamond").ramps[0])
)


def _square(level: int = 2) -> np.ndarray:
    """8x8 canvas, opaque 6x6 square at rows/cols 1-6: silhouette ring 1/6, inner ring 2/5."""
    img = np.zeros((8, 8, 4), dtype=np.uint8)
    img[1:7, 1:7] = rgba_of(STONE[level])
    return img


def test_top_left_shades_the_ring_inside_the_silhouette() -> None:
    out = apply_light(_square(), PALETTE, LightDirection.TOP_LEFT)
    assert tuple(out[2, 3]) == rgba_of(STONE[3])  # inner top: lighter
    assert tuple(out[3, 2]) == rgba_of(STONE[3])  # inner left: lighter
    assert tuple(out[5, 3]) == rgba_of(STONE[1])  # inner bottom: darker
    assert tuple(out[3, 5]) == rgba_of(STONE[1])  # inner right: darker
    assert tuple(out[3, 3]) == rgba_of(STONE[2])  # middle: unchanged
    assert tuple(out[2, 5]) == rgba_of(STONE[2])  # inner top-right: lit and shaded -> unchanged
    np.testing.assert_array_equal(out[..., 3], _square()[..., 3])


def test_silhouette_keeps_its_color() -> None:
    img = _square()
    out = apply_light(img, PALETTE, LightDirection.TOP_LEFT)
    edge = silhouette_edge(img)
    np.testing.assert_array_equal(out[edge], img[edge])


def test_outline_stays_darkest_after_light() -> None:
    """Regression: with outline before light, light used to brighten the top-left outline."""
    lined = outline(gem_item(DIAMOND), "darken_base", PALETTE)
    out = apply_light(lined, PALETTE, LightDirection.TOP_LEFT)
    edge = silhouette_edge(out)
    assert np.all(out[edge][:, :3] == rgba_of(DIAMOND[0])[:3])
    assert not np.array_equal(out[~edge], lined[~edge])  # the inside got shaded


@pytest.mark.parametrize(
    ("direction", "lit", "shaded"),
    [(LightDirection.TOP, (2, 3), (5, 3)), (LightDirection.LEFT, (3, 2), (3, 5))],
)
def test_other_directions(
    direction: LightDirection, lit: tuple[int, int], shaded: tuple[int, int]
) -> None:
    out = apply_light(_square(), PALETTE, direction)
    assert tuple(out[lit]) == rgba_of(STONE[3])
    assert tuple(out[shaded]) == rgba_of(STONE[1])


def test_shift_is_limited_to_the_ramp_ends() -> None:
    lightest = apply_light(_square(level=4), PALETTE, LightDirection.TOP_LEFT)
    darkest = apply_light(_square(level=0), PALETTE, LightDirection.TOP_LEFT)
    assert tuple(lightest[2, 3]) == rgba_of(STONE[4])
    assert tuple(darkest[5, 3]) == rgba_of(STONE[0])


def test_material_borders_are_lit_like_silhouettes() -> None:
    img = np.zeros((8, 8, 4), dtype=np.uint8)
    img[...] = rgba_of(STONE[2])
    img[3:5, 3:5] = rgba_of(DIAMOND[2])  # an ore cluster
    out = apply_light(img, PALETTE, LightDirection.TOP_LEFT, wrap=True)
    assert tuple(out[3, 3]) == rgba_of(DIAMOND[3])  # cluster top-left: lit
    assert tuple(out[4, 4]) == rgba_of(DIAMOND[1])  # cluster bottom-right: shaded
    assert tuple(out[3, 4]) == rgba_of(DIAMOND[2])  # top-right: lit (top) and shaded (right)
    assert tuple(out[2, 3]) == rgba_of(STONE[1])  # stone above the cluster: shaded by it
    assert tuple(out[0, 0]) == rgba_of(STONE[2])  # with wrap, the canvas border is not an edge


def test_without_wrap_the_canvas_border_is_silhouette() -> None:
    img = np.zeros((4, 4, 4), dtype=np.uint8)
    img[...] = rgba_of(STONE[2])
    out = apply_light(img, PALETTE, LightDirection.TOP_LEFT)
    assert tuple(out[0, 1]) == rgba_of(STONE[2])  # border: silhouette, unchanged
    assert tuple(out[1, 1]) == rgba_of(STONE[3])  # next to the top/left border: lit
    assert tuple(out[2, 2]) == rgba_of(STONE[1])  # next to the bottom/right border: shaded


def test_output_is_in_the_palette_even_for_off_palette_input() -> None:
    img = _square()
    img[2:4, 2:4] = (120, 10, 200, 255)
    out = apply_light(img, PALETTE, LightDirection.TOP_LEFT)
    allowed = {c.rgba for c in PALETTE.colors} | {(0, 0, 0, 0)}
    assert {tuple(int(v) for v in px) for px in out.reshape(-1, 4)} <= allowed
