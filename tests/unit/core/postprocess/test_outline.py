import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from fixtures.images import gem_item, rgba_of
from helpers.color import rgb_set
from texture_gen.core.color.presets import get_preset
from texture_gen.core.postprocess import outline
from texture_gen.domain.color import Color, Palette

DIAMOND = tuple(c.to_hex() for c in get_preset("vanilla_diamond").colors)
GOLD = tuple(c.to_hex() for c in get_preset("vanilla_gold").colors)
PALETTE = Palette(
    ramps=(get_preset("vanilla_diamond").ramps[0], get_preset("vanilla_gold").ramps[0])
)
DARKEST = {ramp[0].rgba[:3] for ramp in PALETTE.ramps}


def _boundary(img: np.ndarray) -> np.ndarray:
    """Opaque pixels with a transparent 4-neighbor or touching the canvas border."""
    opaque = np.pad(img[..., 3] > 0, 1, constant_values=False)
    inner = opaque[:-2, 1:-1] & opaque[2:, 1:-1] & opaque[1:-1, :-2] & opaque[1:-1, 2:]
    return (img[..., 3] > 0) & ~inner


_shapes = arrays(np.bool_, st.tuples(st.integers(3, 12), st.integers(3, 12)))


def _two_material_item(mask: np.ndarray) -> np.ndarray:
    img = np.zeros((*mask.shape, 4), dtype=np.uint8)
    img[mask] = rgba_of(DIAMOND[2])
    img[mask & (np.indices(mask.shape)[1] >= mask.shape[1] // 2)] = rgba_of(GOLD[2])
    return img


# --- CA2 -------------------------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(_shapes)
def test_darken_base_puts_the_darkest_tones_on_the_silhouette(mask: np.ndarray) -> None:
    out = outline(_two_material_item(mask), "darken_base", PALETTE)
    assert out.shape == (*mask.shape, 4)
    np.testing.assert_array_equal(out[..., 3] > 0, mask)
    edge = out[_boundary(out)]
    assert {tuple(int(v) for v in px[:3]) for px in edge} <= DARKEST


def test_outline_is_inside_and_uses_the_inner_neighbor_ramp() -> None:
    img = gem_item(DIAMOND)
    out = outline(img, "darken_base", PALETTE)
    np.testing.assert_array_equal(out[..., 3], img[..., 3])  # same silhouette: inner outline
    boundary = _boundary(img)
    assert np.all(out[boundary][:, :3] == rgba_of(DIAMOND[0])[:3])
    np.testing.assert_array_equal(out[~boundary], img[~boundary])  # inside untouched


def test_object_touching_the_canvas_gets_an_outline_there_too() -> None:
    img = np.zeros((6, 6, 4), dtype=np.uint8)
    img[:, :] = rgba_of(GOLD[3])
    out = outline(img, "darken_base", PALETTE)
    assert np.all(out[0, :, :3] == rgba_of(GOLD[0])[:3])
    assert np.all(out[2:4, 2:4] == rgba_of(GOLD[3]))


def test_majority_inner_ramp_decides_the_outline_color() -> None:
    img = np.zeros((5, 7, 4), dtype=np.uint8)
    img[1:4, 1:6] = rgba_of(DIAMOND[2])
    img[2, 3:5] = rgba_of(GOLD[2])  # inner row: 1 diamond, 2 gold
    out = outline(img, "darken_base", PALETTE)
    assert tuple(out[1, 4, :3]) == rgba_of(GOLD[0])[:3]  # inner neighbor below is gold
    assert tuple(out[1, 2, :3]) == rgba_of(DIAMOND[0])[:3]


def test_single_uses_the_given_color_opaque() -> None:
    img = gem_item(DIAMOND)
    out = outline(img, "single", color=Color("#2a1010cc"))
    assert np.all(out[_boundary(img)] == (0x2A, 0x10, 0x10, 255))


def test_none_returns_a_copy() -> None:
    img = gem_item(DIAMOND)
    out = outline(img, "none")
    np.testing.assert_array_equal(out, img)
    assert out is not img


def test_never_pure_black_from_darken_base() -> None:
    out = outline(gem_item(DIAMOND), "darken_base", PALETTE)
    assert (0, 0, 0) not in rgb_set([Color.from_rgba(*map(int, px)) for px in out[out[..., 3] > 0]])


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"mode": "darken_base"}, "palette"),
        ({"mode": "single"}, "color"),
        ({"mode": "glow"}, "outline"),
    ],
)
def test_invalid_arguments(kwargs: dict[str, str], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        outline(gem_item(DIAMOND), **kwargs)  # type: ignore[arg-type]
