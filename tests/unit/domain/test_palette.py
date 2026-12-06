import pytest
from pydantic import ValidationError

from texture_gen.domain.color import Color, Palette


def test_palette_keeps_ramps_and_lists_unique_colors_in_order() -> None:
    palette = Palette(
        ramps=(
            (Color("#101820"), Color("#203040")),
            (Color("#203040"), Color("#a0b0c0")),
        )
    )
    assert len(palette.ramps) == 2
    assert [c.to_hex() for c in palette.colors] == ["#101820", "#203040", "#a0b0c0"]


def test_palette_parses_hex_strings() -> None:
    palette = Palette.model_validate({"ramps": [["#101820", "#203040"]]})
    assert palette.ramps == ((Color("#101820"), Color("#203040")),)


@pytest.mark.parametrize("ramps", [(), ((),)])
def test_palette_rejects_empty(ramps: tuple[tuple[Color, ...], ...]) -> None:
    with pytest.raises(ValidationError):
        Palette(ramps=ramps)


def test_palette_is_frozen() -> None:
    palette = Palette(ramps=((Color("#101820"),),))
    with pytest.raises(ValidationError):
        palette.ramps = ()  # type: ignore[misc]
