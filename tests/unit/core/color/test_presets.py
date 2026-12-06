import itertools

import pytest

from helpers.color import lightness
from texture_gen.core.color import presets
from texture_gen.core.color.presets import get_preset, list_presets, register_preset
from texture_gen.domain.color import Color, Palette
from texture_gen.errors import SpecError

REQUIRED = {
    "vanilla_stone",
    "vanilla_wood_oak",
    "vanilla_dirt",
    "vanilla_iron",
    "vanilla_gold",
    "vanilla_diamond",
    "vanilla_grass",
}


def test_required_presets_exist() -> None:
    assert set(list_presets()) >= REQUIRED
    assert list_presets() == sorted(list_presets())


# --- CA6 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", list_presets())
def test_preset_has_three_to_six_tones_without_pure_black_or_white(name: str) -> None:
    palette = get_preset(name)
    assert 3 <= len(palette.colors) <= 6
    assert Color("#000000") not in palette.colors
    assert Color("#ffffff") not in palette.colors


@pytest.mark.parametrize("name", list_presets())
def test_preset_ramps_go_dark_to_light(name: str) -> None:
    for ramp in get_preset(name).ramps:
        ls = [lightness(c) for c in ramp]
        assert all(a < b for a, b in itertools.pairwise(ls))


def test_unknown_preset_lists_the_available_ones() -> None:
    with pytest.raises(SpecError, match="vanilla_stone"):
        get_preset("nope")


def test_register_preset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(presets, "_PRESETS", dict(presets._PRESETS))

    @register_preset("test_custom")
    def _custom() -> Palette:
        return Palette(ramps=((Color("#202020"), Color("#404040"), Color("#606060")),))

    assert "test_custom" in list_presets()
    assert get_preset("test_custom") == _custom()


def test_register_duplicate_or_bad_name_fails() -> None:
    with pytest.raises(ValueError, match="already registered"):
        register_preset("vanilla_stone")
    with pytest.raises(ValueError, match="snake_case"):
        register_preset("Bad-Name")
