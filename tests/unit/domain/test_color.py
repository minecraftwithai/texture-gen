import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from texture_gen.domain.color import Color, PaletteSpec, RampSpec

channel = st.integers(min_value=0, max_value=255)


# --- CA5 -------------------------------------------------------------------------------------
def test_color_parses_rgb_hex() -> None:
    assert Color("#3fd4c8").rgba == (63, 212, 200, 255)


def test_color_parses_rgba_hex() -> None:
    assert Color("#3fd4c880").rgba == (63, 212, 200, 128)


def test_color_is_case_insensitive_and_normalized() -> None:
    assert Color("#3FD4C8") == Color("#3fd4c8")
    assert Color("#3FD4C8FF").to_hex() == "#3fd4c8"


def test_to_hex_keeps_alpha_only_when_not_opaque() -> None:
    assert Color("#3fd4c8").to_hex() == "#3fd4c8"
    assert Color("#3fd4c800").to_hex() == "#3fd4c800"


@pytest.mark.parametrize(
    "bad",
    ["3fd4c8", "#3fd4c", "#3fd4c8f", "#3fd4c8fff", "#gggggg", "", "red", "#3fd 4c8"],
)
def test_invalid_hex_raises(bad: str) -> None:
    with pytest.raises(ValidationError, match="#RRGGBB"):
        Color(bad)


def test_from_rgba() -> None:
    assert Color.from_rgba(63, 212, 200) == Color("#3fd4c8")
    assert Color.from_rgba(1, 2, 3, 4).to_hex() == "#01020304"


def test_from_rgba_rejects_out_of_range() -> None:
    with pytest.raises(ValueError, match="0-255"):
        Color.from_rgba(256, 0, 0)


def test_color_serializes_as_hex_string() -> None:
    assert Color("#3FD4C8").model_dump_json() == '"#3fd4c8"'


@given(channel, channel, channel, channel)
def test_rgba_hex_round_trip(r: int, g: int, b: int, a: int) -> None:
    color = Color.from_rgba(r, g, b, a)
    assert color.rgba == (r, g, b, a)
    assert Color(color.to_hex()) == color


@given(st.text(alphabet="0123456789abcdefABCDEF", min_size=6, max_size=6))
def test_hex_round_trip(digits: str) -> None:
    assert Color(f"#{digits}").to_hex() == f"#{digits.lower()}"


# --- CA6 -------------------------------------------------------------------------------------
def test_color_is_immutable_and_hashable() -> None:
    color = Color("#3fd4c8")
    with pytest.raises(ValidationError):
        color.root = "#000000"  # type: ignore[misc]
    assert len({color, Color("#3FD4C8")}) == 1


# --- RampSpec / PaletteSpec ------------------------------------------------------------------
def test_ramp_defaults() -> None:
    ramp = RampSpec.model_validate({"base": "#3fd4c8"})
    assert ramp.base == Color("#3fd4c8")
    assert ramp.steps == 4
    assert ramp.hue_shift == pytest.approx(0.08)


@pytest.mark.parametrize("steps", [1, 17])
def test_ramp_steps_out_of_range(steps: int) -> None:
    with pytest.raises(ValidationError) as exc:
        RampSpec.model_validate({"base": "#3fd4c8", "steps": steps})
    assert exc.value.errors()[0]["loc"] == ("steps",)


def test_palette_defaults_are_empty() -> None:
    palette = PaletteSpec()
    assert palette.preset is None
    assert palette.accents == ()
    assert palette.extract is False
    assert palette.max_colors is None


def test_palette_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError) as exc:
        PaletteSpec.model_validate({"colours": []})
    assert exc.value.errors()[0]["type"] == "extra_forbidden"
