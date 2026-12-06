import numpy as np
import pytest

from helpers.color import COOL_HUE_DEG, hue_deg, hue_distance
from texture_gen.core.color.extract import extract_palette
from texture_gen.core.color.presets import get_preset
from texture_gen.core.color.ramp import build_ramp
from texture_gen.core.color.resolve import resolve_palette
from texture_gen.domain.color import Color, PaletteSpec, RampSpec
from texture_gen.errors import SpecError


def _cyan_image() -> np.ndarray:
    img = np.zeros((4, 4, 4), dtype=np.uint8)
    img[..., 3] = 255
    shades = [(20, 90, 85), (40, 150, 140), (63, 212, 200), (150, 240, 232)]
    for i, rgb in enumerate(shades):
        img[i, :, :3] = rgb
    return img


def test_preset_then_accents_in_order() -> None:
    spec = PaletteSpec(preset="vanilla_stone", accents=(RampSpec(base=Color("#3fd4c8"), steps=4),))
    palette = resolve_palette(spec)
    stone = get_preset("vanilla_stone")
    assert palette.ramps[: len(stone.ramps)] == stone.ramps
    assert palette.ramps[-1] == tuple(build_ramp(Color("#3fd4c8"), steps=4, hue_shift=0.08))


def test_extract_without_hue_shift_matches_extract_palette() -> None:
    spec = PaletteSpec(extract=True, max_colors=4, ramp_hue_shift=0.0)
    assert resolve_palette(spec, _cyan_image()) == extract_palette(_cyan_image(), 4)


def test_extract_uses_default_max_colors() -> None:
    spec = PaletteSpec(extract=True)
    assert len(resolve_palette(spec, _cyan_image(), default_max_colors=2).colors) <= 2


def test_extracted_ramps_get_hue_shift_without_new_colors() -> None:
    spec = PaletteSpec(extract=True, max_colors=4, ramp_hue_shift=0.2)
    shifted = resolve_palette(spec, _cyan_image())
    plain = extract_palette(_cyan_image(), 4)
    assert len(shifted.colors) <= len(plain.colors)
    dark_shifted, dark_plain = shifted.ramps[0][0], plain.ramps[0][0]
    assert hue_distance(hue_deg(dark_shifted), COOL_HUE_DEG) < hue_distance(
        hue_deg(dark_plain), COOL_HUE_DEG
    )


@pytest.mark.parametrize(
    ("spec", "match"),
    [
        (PaletteSpec(preset="does_not_exist"), "vanilla_stone"),
        (PaletteSpec(extract=True), "reference"),
        (PaletteSpec(), "palette.preset"),
    ],
)
def test_errors_are_actionable(spec: PaletteSpec, match: str) -> None:
    with pytest.raises(SpecError, match=match):
        resolve_palette(spec)
