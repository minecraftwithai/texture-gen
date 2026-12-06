"""Default post-processing order (SPEC-011 will build it from PostSpec): CA4, CA6 and goldens."""

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from fixtures.images import gem_item, rgba_of, smooth_noise_block
from helpers.color import opaque_rgb, rgb_set
from texture_gen.core.color.presets import get_preset
from texture_gen.core.color.quantize import quantize
from texture_gen.core.postprocess import (
    apply_light,
    clamp_palette,
    make_seamless,
    outline,
    remove_orphans,
)
from texture_gen.domain.color import Palette
from texture_gen.domain.types import LightDirection

DIAMOND_PALETTE = get_preset("vanilla_diamond")
DIAMOND = tuple(c.to_hex() for c in DIAMOND_PALETTE.colors)
STONE = tuple(c.to_hex() for c in get_preset("vanilla_stone").colors)
ORE_PALETTE = Palette(ramps=(*get_preset("vanilla_stone").ramps, *DIAMOND_PALETTE.ramps))


def item_pipeline(img: np.ndarray, palette: Palette) -> np.ndarray:
    img = remove_orphans(img)
    img = outline(img, "darken_base", palette)
    img = apply_light(img, palette, LightDirection.TOP_LEFT)
    return clamp_palette(img, palette)


def block_pipeline(img: np.ndarray, palette: Palette) -> np.ndarray:
    img = remove_orphans(img, wrap=True)
    img = apply_light(img, palette, LightDirection.TOP_LEFT, wrap=True)
    img = make_seamless(img, "wrap_blend", palette)
    return clamp_palette(img, palette)


def ore_block(seed: int = 4) -> np.ndarray:
    img = smooth_noise_block(STONE, seed=seed)
    img[4:7, 9:12] = rgba_of(DIAMOND[2])
    img[10:12, 3:6] = rgba_of(DIAMOND[3])
    return img


# --- CA4 -------------------------------------------------------------------------------------
@settings(max_examples=40, deadline=None)
@given(arrays(np.uint8, st.tuples(st.integers(4, 16), st.integers(4, 16), st.just(4))))
def test_item_pipeline_never_leaves_the_palette(img: np.ndarray) -> None:
    out = item_pipeline(img, ORE_PALETTE)
    assert opaque_rgb(out) <= rgb_set(ORE_PALETTE.colors)
    assert set(np.unique(out[..., 3]).tolist()) <= {0, 255}


@settings(max_examples=40, deadline=None)
@given(arrays(np.uint8, st.tuples(st.integers(4, 16), st.integers(4, 16), st.just(4))))
def test_block_pipeline_never_leaves_the_palette(img: np.ndarray) -> None:
    out = block_pipeline(img, ORE_PALETTE)
    assert opaque_rgb(out) <= rgb_set(ORE_PALETTE.colors)


@settings(max_examples=40, deadline=None)
@given(arrays(np.uint8, st.tuples(st.integers(4, 16), st.integers(4, 16), st.just(4))))
def test_steps_keep_palette_colors_even_without_clamp(img: np.ndarray) -> None:
    quantized = quantize(img, ORE_PALETTE)
    out = apply_light(
        outline(remove_orphans(quantized), "darken_base", ORE_PALETTE),
        ORE_PALETTE,
        LightDirection.TOP_LEFT,
    )
    assert opaque_rgb(out) <= rgb_set(ORE_PALETTE.colors)


# --- CA6 -------------------------------------------------------------------------------------
@settings(max_examples=40, deadline=None)
@given(arrays(np.uint8, st.tuples(st.integers(1, 16), st.integers(1, 16), st.just(4))))
def test_clamp_palette_is_idempotent(img: np.ndarray) -> None:
    once = clamp_palette(img, ORE_PALETTE)
    np.testing.assert_array_equal(clamp_palette(once, ORE_PALETTE), once)


# --- goldens (before / after) ----------------------------------------------------------------
def test_golden_item(golden: object) -> None:
    before = gem_item(DIAMOND)
    golden("postprocess/item_before", before)  # type: ignore[operator]
    golden("postprocess/item_after", item_pipeline(before, DIAMOND_PALETTE))  # type: ignore[operator]


def test_golden_block(golden: object) -> None:
    before = ore_block()
    golden("postprocess/block_before", before)  # type: ignore[operator]
    golden("postprocess/block_after", block_pipeline(before, ORE_PALETTE))  # type: ignore[operator]
