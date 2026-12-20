"""Recoloring an entity atlas (SPEC-017): CA3, CA4 and decision D3 (alpha > 0)."""

import numpy as np
import pytest

from helpers.vanilla import (
    CYAN,
    GREEN,
    MOB_GHOST,
    MOB_GHOST_ALPHA,
    MOB_HANDS,
    MOB_HEAD,
    MOB_SHIRT,
    fake_mob,
    fake_sword,
)
from texture_gen.core.vanilla import color_counts, recolor
from texture_gen.domain.color import Color
from texture_gen.domain.vanilla import RecolorSpec
from texture_gen.errors import SpecError

RED = Color("#b0283a")
NAVY = Color("#1c2440")


def _changed(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.any(a != b, axis=-1)


def _region(*areas: tuple[slice, slice]) -> np.ndarray:
    mask = np.zeros(fake_mob().shape[:2], dtype=bool)
    for rows, cols in areas:
        mask[rows, cols] = True
    return mask


def _rule(source: str, to: Color, area: tuple[int, int, int, int] | None = None) -> RecolorSpec:
    return RecolorSpec(source=Color(source), to=to, area=area)


def test_two_color_rules_change_their_own_group() -> None:
    mob = fake_mob()
    out = recolor(mob, [_rule(GREEN[2], RED), _rule(CYAN[2], NAVY)])
    changed = _changed(out, mob)
    green = _region(MOB_HEAD, MOB_HANDS)
    green[MOB_GHOST] = True
    shirt = _region(MOB_SHIRT)
    assert np.array_equal(changed, green | shirt)
    assert np.array_equal(out[..., 3], mob[..., 3])


def test_green_rule_alone_leaves_the_shirt() -> None:
    mob = fake_mob()
    out = recolor(mob, [_rule(GREEN[2], RED)])
    shirt = _region(MOB_SHIRT)
    assert np.array_equal(out[shirt], mob[shirt])


def test_semi_transparent_pixels_are_recolored_and_keep_alpha() -> None:
    mob = fake_mob()
    out = recolor(mob, [_rule(GREEN[2], RED)])
    assert tuple(out[MOB_GHOST][:3]) != tuple(mob[MOB_GHOST][:3])
    assert out[MOB_GHOST][3] == MOB_GHOST_ALPHA


def test_area_limits_the_rule() -> None:
    mob = fake_mob()
    head_only = (0, 0, 32, 16)  # x, y, width, height
    out = recolor(mob, [_rule(GREEN[2], RED, head_only)])
    changed = _changed(out, mob)
    assert np.array_equal(changed, _region(MOB_HEAD))
    hands = _region(MOB_HANDS)
    assert np.array_equal(out[hands], mob[hands])


def test_area_can_select_a_part_of_the_shirt() -> None:
    mob = fake_mob()
    out = recolor(mob, [_rule(CYAN[2], NAVY, (16, 16, 8, 16))])
    changed = _changed(out, mob)
    expected = np.zeros_like(changed)
    expected[16:32, 16:24] = True
    assert np.array_equal(changed, expected)


@pytest.mark.parametrize("area", [(60, 0, 8, 8), (0, 30, 4, 4), (64, 0, 1, 1)])
def test_area_outside_the_texture_names_its_size(area: tuple[int, int, int, int]) -> None:
    with pytest.raises(SpecError, match=r"64x32"):
        recolor(fake_mob(), [_rule(GREEN[2], RED, area)])


def test_area_with_nothing_of_that_color_selects_nothing() -> None:
    with pytest.raises(SpecError, match=r"selected no pixel"):
        recolor(fake_mob(), [_rule(CYAN[2], NAVY, (0, 0, 8, 8))])


def test_area_works_on_items_too() -> None:
    sword = fake_sword()
    out = recolor(sword, [_rule(CYAN[2], RED, (8, 0, 8, 8))])
    changed = _changed(out, sword)
    assert changed.any()
    assert not changed[:, :8].any()
    assert not changed[8:, :].any()


def test_color_counts_include_semi_transparent_pixels() -> None:
    mob = fake_mob()
    visible = int(np.count_nonzero(mob[..., 3]))
    assert sum(c.pixels for c in color_counts(mob)) == visible
