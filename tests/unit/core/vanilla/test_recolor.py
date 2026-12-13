"""Recoloring a vanilla texture (CA4, CA5)."""

import math

import numpy as np
import pytest

from helpers.vanilla import BROWN, CYAN, ORE_PIXELS, fake_ore, fake_stone, fake_sword
from texture_gen.core.color.oklab import color_to_oklab, srgb_to_oklab
from texture_gen.core.vanilla import recolor
from texture_gen.domain.color import Color
from texture_gen.domain.vanilla import RecolorSpec
from texture_gen.errors import SpecError

RUBY = Color("#d01c3a")


def _hue(lab: np.ndarray) -> float:
    return math.atan2(float(lab[..., 2].mean()), float(lab[..., 1].mean()))


def _changed(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.any(a != b, axis=-1)


def test_with_base_only_the_ore_changes() -> None:
    ore = fake_ore()
    out = recolor(ore, [RecolorSpec(to=RUBY)], base=fake_stone())
    changed = _changed(out, ore)
    expected = np.zeros((16, 16), dtype=bool)
    for y, x in ORE_PIXELS:
        expected[y, x] = True
    assert np.array_equal(changed, expected)
    assert np.array_equal(out[..., 3], ore[..., 3])


def test_tone_order_and_hue_follow_the_target() -> None:
    ore = fake_ore()
    out = recolor(ore, [RecolorSpec(to=RUBY)], base=fake_stone())
    coords = list(ORE_PIXELS)
    before = srgb_to_oklab(np.array([ore[y, x, :3] for y, x in coords]))[:, 0]
    after_lab = srgb_to_oklab(np.array([out[y, x, :3] for y, x in coords]))
    order_before = np.argsort(before, kind="stable")
    assert np.all(np.diff(after_lab[order_before, 0]) >= -1e-3)
    chromatic = np.hypot(after_lab[:, 1], after_lab[:, 2]) >= 0.03
    target = color_to_oklab(RUBY)
    delta = abs(_hue(after_lab[chromatic]) - _hue(target))
    assert min(delta, 2 * math.pi - delta) <= math.radians(10)


def test_source_color_selects_its_group_only() -> None:
    sword = fake_sword()
    out = recolor(sword, [RecolorSpec(source=Color(CYAN[2]), to=RUBY)])
    handle = np.zeros((16, 16), dtype=bool)
    brown = {tuple(int(c) for c in Color(h).rgba[:3]) for h in BROWN}
    for y in range(16):
        for x in range(16):
            rgb = tuple(int(c) for c in sword[y, x, :3])
            if sword[y, x, 3] and rgb in brown:
                assert tuple(out[y, x]) == tuple(sword[y, x]), (y, x)
                handle[y, x] = True
    assert handle.any()
    assert _changed(out, sword).sum() == np.count_nonzero(sword[..., 3]) - handle.sum()


def test_auto_without_base_takes_the_dominant_hue() -> None:
    sword = fake_sword()
    auto = recolor(sword, [RecolorSpec(to=RUBY)])
    explicit = recolor(sword, [RecolorSpec(source=Color(CYAN[2]), to=RUBY)])
    assert np.array_equal(auto, explicit)


def test_later_rules_skip_recolored_pixels() -> None:
    sword = fake_sword()
    gold = Color("#e0b030")
    out = recolor(
        sword,
        [RecolorSpec(source=Color(CYAN[2]), to=RUBY), RecolorSpec(source=Color(BROWN[1]), to=gold)],
    )
    once = recolor(sword, [RecolorSpec(source=Color(CYAN[2]), to=RUBY)])
    blade = _changed(once, sword)
    assert np.array_equal(out[blade], once[blade])
    assert _changed(out, once).sum() > 0


def test_achromatic_selection_is_colorized() -> None:
    stone = fake_stone()
    out = recolor(stone, [RecolorSpec(to=RUBY)], base=np.zeros_like(stone))
    lab = srgb_to_oklab(out[..., :3])
    assert float(np.hypot(lab[..., 1], lab[..., 2]).mean()) > 0.05


def test_same_input_same_bytes() -> None:
    args = (fake_ore(), [RecolorSpec(to=RUBY)])
    assert (
        recolor(*args, base=fake_stone()).tobytes() == recolor(*args, base=fake_stone()).tobytes()
    )


def test_empty_selection_is_an_actionable_error() -> None:
    with pytest.raises(SpecError, match=r"recolor\[0\].*selected no pixel"):
        recolor(fake_stone(), [RecolorSpec(to=RUBY)], base=fake_stone())


def test_base_of_another_size_is_refused() -> None:
    with pytest.raises(SpecError, match="base"):
        recolor(fake_ore(), [RecolorSpec(to=RUBY)], base=np.zeros((32, 32, 4), np.uint8))
