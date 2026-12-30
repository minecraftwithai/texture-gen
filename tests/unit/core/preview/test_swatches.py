"""palette_swatches / used_colors (SPEC-009): the "used palette" panel."""

import numpy as np

from fixtures.images import rgba_of
from texture_gen.core.color.presets import get_preset
from texture_gen.core.preview import LABEL_COLOR, SHEET_BG, palette_swatches, used_colors
from texture_gen.core.preview.swatches import SWATCH
from texture_gen.domain.color import Color, Palette

STONE = get_preset("vanilla_stone")
DIAMOND = get_preset("vanilla_diamond")


def _image(colors: list[Color], transparent: int = 0) -> np.ndarray:
    img = np.zeros((1, len(colors) + transparent, 4), dtype=np.uint8)
    for i, c in enumerate(colors):
        img[0, i] = rgba_of(c.to_hex())
    return img


def test_used_colors_follow_palette_order() -> None:
    palette = Palette(ramps=(*STONE.ramps, *DIAMOND.ramps))
    picked = [DIAMOND.colors[2], STONE.colors[3], DIAMOND.colors[0], STONE.colors[0]]
    used = used_colors(_image(picked, transparent=2), palette)
    assert used == [STONE.colors[0], STONE.colors[3], DIAMOND.colors[0], DIAMOND.colors[2]]


def test_colors_outside_the_palette_come_last_by_lightness() -> None:
    extra_dark, extra_light = Color("#202a30"), Color("#e0d0c0")
    used = used_colors(_image([extra_light, STONE.colors[1], extra_dark]), STONE)
    assert used == [STONE.colors[1], extra_dark, extra_light]


def test_without_palette_colors_are_sorted_dark_to_light() -> None:
    colors = [Color("#e0d0c0"), Color("#202a30"), Color("#808080")]
    assert used_colors(_image(colors)) == [colors[1], colors[2], colors[0]]


def test_see_through_colors_count_and_empty_pixels_do_not() -> None:
    img = np.array([[[10, 20, 30, 0], [40, 50, 60, 40]]], dtype=np.uint8)
    assert used_colors(img) == [Color("#28323c")]


def _find_swatches(panel: np.ndarray, color: Color) -> int:
    """How many solid SWATCH×SWATCH squares of ``color`` the panel holds."""
    mask = np.all(panel[..., :3] == color.rgba[:3], axis=-1)
    found = 0
    for y, x in np.argwhere(mask):
        if y + SWATCH <= mask.shape[0] and x + SWATCH <= mask.shape[1]:
            window = mask[y : y + SWATCH, x : x + SWATCH]
            if window.all() and (y == 0 or not mask[y - 1, x]) and (x == 0 or not mask[y, x - 1]):
                found += 1
    return found


def test_panel_draws_one_swatch_per_used_color() -> None:
    colors = list(DIAMOND.colors)
    panel = palette_swatches(_image(colors), DIAMOND)
    assert np.all(panel[..., 3] == 255)
    for c in colors:
        assert _find_swatches(panel, c) == 1


def test_many_colors_open_new_columns() -> None:
    rng = np.random.default_rng(5)
    rgb = rng.choice(256, size=(40, 3), replace=True).astype(np.uint8)
    img = np.concatenate([rgb[None], np.full((1, 40, 1), 255, np.uint8)], axis=-1)
    few = palette_swatches(img[:, :10])
    many = palette_swatches(img)
    assert many.shape[1] > 2 * few.shape[1]
    assert many.shape[0] == palette_swatches(img[:, :16]).shape[0]


def test_more_than_64_colors_are_capped_with_a_count() -> None:
    rgb = np.stack(np.unravel_index(np.arange(100), (5, 5, 4)), axis=-1).astype(np.uint8) * 50
    img = np.concatenate([rgb[None], np.full((1, 100, 1), 255, np.uint8)], axis=-1)
    assert len(used_colors(img)) == 100
    capped = palette_swatches(img)
    shown = used_colors(img)[:63]
    assert all(_find_swatches(capped, c) == 1 for c in shown[::10])
    assert _find_swatches(capped, used_colors(img)[63]) == 0
    assert capped.shape == palette_swatches(img[:, :64]).shape


def test_empty_image_gives_a_small_panel() -> None:
    panel = palette_swatches(np.zeros((4, 4, 4), dtype=np.uint8))
    assert panel.ndim == 3 and panel.shape[2] == 4
    assert 0 < panel.shape[0] <= 40
    assert {tuple(px) for px in panel[..., :3].reshape(-1, 3).tolist()} == {
        tuple(SHEET_BG),
        tuple(LABEL_COLOR),
    }
