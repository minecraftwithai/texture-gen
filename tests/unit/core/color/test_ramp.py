import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from helpers.color import COOL_HUE_DEG, WARM_HUE_DEG, hue_deg, hue_distance, lightness
from texture_gen.core.color.ramp import build_ramp
from texture_gen.domain.color import Color

BLACK = Color("#000000")
WHITE = Color("#ffffff")

colors = st.tuples(st.integers(0, 255), st.integers(0, 255), st.integers(0, 255)).map(
    lambda rgb: Color.from_rgba(*rgb)
)


# --- CA2 -------------------------------------------------------------------------------------
def test_five_steps_with_strictly_increasing_lightness() -> None:
    ramp = build_ramp(Color("#3fd4c8"), steps=5, hue_shift=0.08)
    assert len(ramp) == 5
    ls = [lightness(c) for c in ramp]
    assert all(a < b for a, b in itertools.pairwise(ls))


@given(colors, st.integers(2, 8), st.floats(0.0, 0.5))
def test_lightness_strictly_increasing_for_any_base(base: Color, steps: int, shift: float) -> None:
    ramp = build_ramp(base, steps=steps, hue_shift=shift)
    ls = [lightness(c) for c in ramp]
    assert len(ramp) == steps
    assert all(a < b for a, b in itertools.pairwise(ls))


@given(colors, st.integers(2, 16), st.floats(0.0, 0.5), st.floats(0.2, 2.0))
def test_never_pure_black_or_white(base: Color, steps: int, shift: float, contrast: float) -> None:
    ramp = build_ramp(base, steps=steps, hue_shift=shift, contrast=contrast)
    assert BLACK not in ramp
    assert WHITE not in ramp


def test_base_sits_in_the_middle_without_hue_shift() -> None:
    base = Color("#7a5f36")
    ramp = build_ramp(base, steps=5, hue_shift=0.0)
    middle = ramp[2]
    assert max(abs(x - y) for x, y in zip(middle.rgba, base.rgba, strict=True)) <= 1


def test_contrast_widens_the_lightness_range() -> None:
    base = Color("#7a5f36")
    low = build_ramp(base, steps=4, contrast=0.5)
    high = build_ramp(base, steps=4, contrast=1.5)
    assert lightness(high[-1]) - lightness(high[0]) > lightness(low[-1]) - lightness(low[0])


def test_very_high_contrast_is_compressed_into_the_lightness_bounds() -> None:
    ramp = build_ramp(Color("#7a5f36"), steps=9, contrast=3.0)
    ls = [lightness(c) for c in ramp]
    assert all(a < b for a, b in itertools.pairwise(ls))
    assert Color("#000000") not in ramp
    assert Color("#ffffff") not in ramp


# --- CA3 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("hex_", ["#3fd4c8", "#c0283a", "#6fa83f", "#7a4fb0"])
def test_hue_shift_cools_shadows_and_warms_highlights(hex_: str) -> None:
    base = Color(hex_)
    ramp = build_ramp(base, steps=5, hue_shift=0.08)
    base_hue = hue_deg(base)
    darkest, lightest = hue_deg(ramp[0]), hue_deg(ramp[-1])
    assert hue_distance(darkest, COOL_HUE_DEG) < hue_distance(base_hue, COOL_HUE_DEG)
    assert hue_distance(lightest, WARM_HUE_DEG) < hue_distance(base_hue, WARM_HUE_DEG)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [({"steps": 1}, "steps"), ({"contrast": 0.0}, "contrast"), ({"hue_shift": -0.1}, "hue_shift")],
)
def test_invalid_arguments(kwargs: dict[str, float], match: str) -> None:
    args: dict[str, float] = {"steps": 4} | kwargs
    with pytest.raises(ValueError, match=match):
        build_ramp(Color("#3fd4c8"), **args)  # type: ignore[arg-type]
