"""CA1: a positive and a negative case for every built-in rule."""

import numpy as np
import pytest

from fixtures.images import circle_mask, gem_item, periodic_noise_block, rgba_of, solid
from texture_gen.core.color.presets import get_preset
from texture_gen.core.postprocess import outline, remove_orphans
from texture_gen.core.validation import ValidationContext, list_rules, validate
from texture_gen.domain.color import Color
from texture_gen.domain.report import Issue
from texture_gen.domain.types import Severity, TextureKind

STONE = tuple(c.to_hex() for c in get_preset("vanilla_stone").colors)
DIAMOND_PALETTE = get_preset("vanilla_diamond")
DIAMOND = tuple(c.to_hex() for c in DIAMOND_PALETTE.colors)
ITEM = ValidationContext(kind=TextureKind.ITEM)
BLOCK = ValidationContext(kind=TextureKind.BLOCK)


def _codes(img: np.ndarray, ctx: ValidationContext) -> set[str]:
    return {issue.code for issue in validate(img, ctx).issues}


def _issue(img: np.ndarray, ctx: ValidationContext, code: str) -> Issue:
    (found,) = [issue for issue in validate(img, ctx).issues if issue.code == code]
    return found


def _block_with_tones(levels: list[int]) -> np.ndarray:
    img = periodic_noise_block(STONE, seed=0)
    for i, level in enumerate(levels):
        img[i * 2 : i * 2 + 2, 0:2] = rgba_of(STONE[level])
    return img


def _clean_item() -> np.ndarray:
    return outline(gem_item(DIAMOND, orphans=0), "darken_base", DIAMOND_PALETTE)


def test_builtin_rules_are_registered() -> None:
    assert {
        "TOO_MANY_COLORS",
        "ORPHANS",
        "LOW_CONTRAST",
        "NOT_SEAMLESS",
        "FRAGMENTED",
        "TOO_SMALL",
        "TOO_LARGE",
        "SILHOUETTE_LOSS",
        "PURE_BLACK_OUTLINE",
    } <= {rule.code for rule in list_rules()}


def test_clean_item_and_block_have_no_issues() -> None:
    assert _codes(_clean_item(), ITEM) == set()
    block = remove_orphans(periodic_noise_block(STONE, seed=2), wrap=True)
    assert _codes(block, BLOCK) == set()


# --- TOO_MANY_COLORS -------------------------------------------------------------------------
def test_too_many_colors() -> None:
    img = solid(4, 4, (90, 90, 90))
    for i in range(4):
        img[i, 0] = (40 * i, 100, 100, 255)  # 5 colors
    issue = _issue(img, ValidationContext(kind=TextureKind.BLOCK, max_colors=4), "TOO_MANY_COLORS")
    assert issue.severity is Severity.ERROR
    assert "5" in issue.message
    assert "4" in issue.message
    assert issue.hint is not None
    assert "max_colors" in issue.hint
    at_limit = ValidationContext(kind=TextureKind.BLOCK, max_colors=5)
    assert "TOO_MANY_COLORS" not in _codes(img, at_limit)
    assert "TOO_MANY_COLORS" not in _codes(img, BLOCK)  # no limit set


# --- ORPHANS ---------------------------------------------------------------------------------
def test_orphans() -> None:
    img = solid(6, 6, rgba_of(STONE[2])[:3])
    img[2, 2] = rgba_of(STONE[4])
    issue = _issue(img, BLOCK, "ORPHANS")
    assert issue.severity is Severity.WARNING
    assert "1" in issue.message
    assert "ORPHANS" not in _codes(solid(6, 6, rgba_of(STONE[2])[:3]), BLOCK)


# --- LOW_CONTRAST ----------------------------------------------------------------------------
def test_low_contrast() -> None:
    two_neighbors = solid(8, 8, rgba_of(STONE[2])[:3])
    two_neighbors[:4] = rgba_of(STONE[3])
    assert "LOW_CONTRAST" in _codes(two_neighbors, BLOCK)
    three_tones = two_neighbors.copy()
    three_tones[6:] = rgba_of(STONE[1])
    assert "LOW_CONTRAST" not in _codes(three_tones, BLOCK)
    assert "LOW_CONTRAST" not in _codes(np.zeros((8, 8, 4), dtype=np.uint8), ITEM)  # nothing opaque


# --- NOT_SEAMLESS ----------------------------------------------------------------------------
def _gradient_block() -> np.ndarray:
    img = np.zeros((16, 16, 4), dtype=np.uint8)
    for x in range(16):
        img[:, x] = rgba_of(STONE[x * len(STONE) // 16])
    return img


def test_not_seamless() -> None:
    issue = _issue(_gradient_block(), BLOCK, "NOT_SEAMLESS")
    assert issue.severity is Severity.ERROR
    assert issue.hint == "Set post.tiling='seamless'"
    assert "NOT_SEAMLESS" not in _codes(periodic_noise_block(STONE, seed=3), BLOCK)
    no_tiling = ValidationContext(kind=TextureKind.BLOCK, expect_seamless=False)
    assert "NOT_SEAMLESS" not in _codes(_gradient_block(), no_tiling)
    assert "NOT_SEAMLESS" not in _codes(_gradient_block(), ITEM)  # blocks only


# --- FRAGMENTED ------------------------------------------------------------------------------
def test_fragmented() -> None:
    img = _clean_item()
    img[0, 0] = rgba_of(DIAMOND[0])  # a loose piece in the corner
    assert "FRAGMENTED" in _codes(img, ITEM)
    diagonal = np.zeros((16, 16, 4), dtype=np.uint8)
    diagonal[np.eye(16, dtype=bool)[::-1]] = rgba_of(DIAMOND[1])
    assert "FRAGMENTED" not in _codes(diagonal, ITEM)  # 8-connected
    assert "FRAGMENTED" not in _codes(img, BLOCK)  # items only


# --- TOO_SMALL / TOO_LARGE -------------------------------------------------------------------
def test_too_small_and_too_large() -> None:
    tiny = np.zeros((16, 16, 4), dtype=np.uint8)
    tiny[7:9, 7:9] = rgba_of(DIAMOND[2])
    assert "TOO_SMALL" in _codes(tiny, ITEM)
    full = solid(16, 16, rgba_of(DIAMOND[2])[:3])
    assert "TOO_LARGE" in _codes(full, ITEM)
    assert not {"TOO_SMALL", "TOO_LARGE"} & _codes(_clean_item(), ITEM)
    assert "TOO_LARGE" not in _codes(full, BLOCK)


# --- SILHOUETTE_LOSS -------------------------------------------------------------------------
def test_silhouette_loss() -> None:
    reference = np.repeat(np.repeat(circle_mask(16, 6), 4, axis=0), 4, axis=1)
    ctx = ValidationContext(kind=TextureKind.ITEM, reference_mask=reference)
    same = np.zeros((16, 16, 4), dtype=np.uint8)
    same[circle_mask(16, 6)] = rgba_of(DIAMOND[2])
    assert "SILHOUETTE_LOSS" not in _codes(same, ctx)
    assert "SILHOUETTE_LOSS" in _codes(np.roll(same, 6, axis=1), ctx)
    assert "SILHOUETTE_LOSS" not in _codes(np.roll(same, 6, axis=1), ITEM)  # no reference


# --- PURE_BLACK_OUTLINE ----------------------------------------------------------------------
def test_pure_black_outline() -> None:
    black = outline(gem_item(DIAMOND, orphans=0), "single", color=Color("#000000"))
    assert "PURE_BLACK_OUTLINE" in _codes(black, ITEM)
    allowed = ValidationContext(kind=TextureKind.ITEM, allow_black_outline=True)
    assert "PURE_BLACK_OUTLINE" not in _codes(black, allowed)
    assert "PURE_BLACK_OUTLINE" not in _codes(_clean_item(), ITEM)


@pytest.mark.parametrize("rule", list_rules(), ids=lambda r: r.code)
def test_rules_declare_kinds(rule: object) -> None:
    assert rule.applies_to <= set(TextureKind)


ENTITY_RULES = {
    "TOO_MANY_COLORS",
    "FAINT_PIXELS",
    "LOW_CONTRAST",
    "OFF_REFERENCE_COLORS",
    "UNPAINTED_FACE",
    "PAINT_OUTSIDE_UV",
}


@pytest.mark.parametrize("rule", list_rules(), ids=lambda r: r.code)
def test_only_general_rules_run_on_entities(rule: object) -> None:
    """SPEC-017: adding ENTITY must not switch on item/block rules (ORPHANS included)."""
    assert (TextureKind.ENTITY in rule.applies_to) == (rule.code in ENTITY_RULES)
