import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from fixtures.images import circle_mask, gem_item, rgba_of, solid
from texture_gen.core.color.presets import get_preset
from texture_gen.core.postprocess import outline
from texture_gen.core.validation import ValidationContext, measure
from texture_gen.domain.types import TextureKind

STONE_PALETTE = get_preset("vanilla_stone")
STONE = tuple(c.to_hex() for c in STONE_PALETTE.colors)
DIAMOND = tuple(c.to_hex() for c in get_preset("vanilla_diamond").colors)
ITEM = ValidationContext(kind=TextureKind.ITEM)
BLOCK = ValidationContext(kind=TextureKind.BLOCK)


def _item(mask: np.ndarray, hex_color: str = STONE[2]) -> np.ndarray:
    img = np.zeros((*mask.shape, 4), dtype=np.uint8)
    img[mask] = rgba_of(hex_color)
    return img


def test_color_count_ignores_transparent_pixels() -> None:
    img = _item(circle_mask(16, 6))
    img[0, 0] = (10, 20, 30, 0)  # transparent, any color
    img[8, 8] = rgba_of(STONE[0])
    assert measure(img, ITEM).color_count == 2


def test_palette_compliance() -> None:
    img = solid(4, 4, rgba_of(STONE[1])[:3])
    img[0, :] = (1, 2, 3, 255)  # 4 of 16 pixels off the palette
    ctx = ValidationContext(kind=TextureKind.BLOCK, palette=STONE_PALETTE)
    assert measure(img, ctx).palette_compliance == pytest.approx(0.75)
    assert measure(img, BLOCK).palette_compliance is None


def test_palette_compliance_of_an_empty_texture_is_one() -> None:
    ctx = ValidationContext(kind=TextureKind.ITEM, palette=STONE_PALETTE)
    assert measure(np.zeros((4, 4, 4), dtype=np.uint8), ctx).palette_compliance == 1.0


def test_orphans_wrap_around_for_seamless_blocks_only() -> None:
    img = solid(4, 4, rgba_of(STONE[2])[:3])
    img[1, 0] = img[1, 3] = rgba_of(STONE[4])  # same color across the left/right seam
    assert measure(img, BLOCK).orphan_pixels == 0
    no_wrap = ValidationContext(kind=TextureKind.BLOCK, expect_seamless=False)
    assert measure(img, no_wrap).orphan_pixels == 2


def test_orphans_count_isolated_pixels() -> None:
    img = solid(8, 8, rgba_of(STONE[2])[:3])
    img[1, 1] = img[5, 2] = rgba_of(STONE[4])  # isolated
    img[3, 5] = img[4, 6] = rgba_of(STONE[0])  # touch diagonally: not orphans
    assert measure(img, BLOCK).orphan_pixels == 2


def test_staircase_outline_has_no_orphans() -> None:
    lined = outline(gem_item(DIAMOND, orphans=0), "darken_base", get_preset("vanilla_diamond"))
    assert measure(lined, ITEM).orphan_pixels == 0


def test_contrast_is_the_lightness_range() -> None:
    img = solid(2, 2, rgba_of(STONE[2])[:3])
    assert measure(img, BLOCK).contrast == 0.0
    img[0, 0] = rgba_of(STONE[4])
    img[1, 1] = rgba_of(STONE[0])
    assert measure(img, BLOCK).contrast == pytest.approx(0.318, abs=0.002)


def test_item_metrics() -> None:
    mask = np.zeros((10, 10), dtype=bool)
    mask[2:5, 2:5] = True
    mask[7:9, 7:9] = True
    metrics = measure(_item(mask), ITEM)
    assert metrics.coverage == pytest.approx(13 / 100)
    assert metrics.components == 2
    assert metrics.tiling_score is None


def test_diagonal_line_is_one_component() -> None:
    assert measure(_item(np.eye(16, dtype=bool)[::-1]), ITEM).components == 1


def test_block_metrics_skip_item_metrics() -> None:
    metrics = measure(solid(4, 4, (90, 90, 90)), BLOCK)
    assert metrics.tiling_score == 1.0
    assert metrics.coverage is None
    assert metrics.components is None
    assert metrics.symmetry is None
    assert metrics.silhouette_iou is None


@pytest.mark.parametrize(
    "mask",
    [
        circle_mask(16, 6),
        # 3 px blade from bottom-left to top-right, centered on the anti-diagonal
        (np.eye(16, dtype=bool) | np.eye(16, k=1, dtype=bool) | np.eye(16, k=-1, dtype=bool))[::-1],
    ],
)
def test_symmetric_silhouettes(mask: np.ndarray) -> None:
    assert measure(_item(mask), ITEM).symmetry == 1.0


def test_asymmetric_silhouette() -> None:
    mask = np.zeros((8, 8), dtype=bool)
    mask[1:7, 1] = True
    mask[1, 1:6] = True
    mask[3, 1:4] = True  # an "F"
    symmetry = measure(_item(mask), ITEM).symmetry
    assert symmetry is not None
    assert symmetry < 0.5


def test_empty_item() -> None:
    metrics = measure(np.zeros((8, 8, 4), dtype=np.uint8), ITEM)
    assert metrics.coverage == 0.0
    assert metrics.components == 0
    assert metrics.symmetry is None
    assert metrics.contrast == 0.0


def test_silhouette_iou_reduces_the_reference_by_area() -> None:
    mask = circle_mask(16, 6)
    big = np.repeat(np.repeat(mask, 8, axis=0), 8, axis=1)  # same disc at 128 px
    ctx = ValidationContext(kind=TextureKind.ITEM, reference_mask=big)
    assert measure(_item(mask), ctx).silhouette_iou == 1.0
    shifted = np.roll(mask, 5, axis=1)
    iou = measure(_item(shifted), ctx).silhouette_iou
    assert iou is not None
    assert iou < 0.75
    assert measure(_item(mask), ITEM).silhouette_iou is None


@settings(max_examples=60, deadline=None)
@given(
    arrays(np.uint8, st.tuples(st.integers(1, 16), st.integers(1, 16), st.just(4))),
    st.sampled_from([TextureKind.ITEM, TextureKind.BLOCK]),
)
def test_measure_never_fails_and_is_deterministic(img: np.ndarray, kind: TextureKind) -> None:
    ctx = ValidationContext(kind=kind, palette=STONE_PALETTE)
    assert measure(img, ctx) == measure(img.copy(), ctx)
