"""Entity preview (SPEC-017): CA6 - atlas with an 8 px coordinate grid, top colors, before/after."""

import numpy as np
import pytest

from helpers.vanilla import fake_mob
from texture_gen.core.preview import entity_panels, entity_sheet
from texture_gen.core.preview.grid import atlas_grid_overlay
from texture_gen.core.preview.sheet import ATLAS_TARGET, comparison_row, compose_sheet
from texture_gen.core.preview.swatches import top_color_entries, top_color_swatches
from texture_gen.core.vanilla import recolor
from texture_gen.domain.color import Color
from texture_gen.domain.vanilla import RecolorSpec


def _wide(width: int, height: int) -> np.ndarray:
    img = np.zeros((height, width, 4), dtype=np.uint8)
    img[: height // 2, : width // 2] = (60, 140, 60, 255)
    return img


@pytest.mark.parametrize(("width", "height", "factor"), [(64, 32, 8), (64, 64, 8), (128, 64, 4)])
def test_atlas_factor_targets_512(width: int, height: int, factor: int) -> None:
    rows = entity_panels(_wide(width, height))
    atlas = rows[0][0]
    assert atlas.label == f"ATLAS ×{factor}"
    assert max(width, height) * factor <= ATLAS_TARGET
    assert atlas.image.shape[0] >= height * factor
    assert atlas.image.shape[1] >= width * factor


def test_sheet_has_atlas_and_palette() -> None:
    rows = entity_panels(fake_mob())
    assert [panel.label for panel in rows[0]] == ["ATLAS ×8", "PALETTE"]
    sheet = entity_sheet(fake_mob())
    assert sheet.ndim == 3
    assert sheet.shape[2] == 4


def test_grid_lines_every_8_pixels() -> None:
    img = np.zeros((32, 64, 4), dtype=np.uint8)
    img[..., :3] = 200
    img[..., 3] = 255
    out = atlas_grid_overlay(img, factor=4, step=8)
    body = out[-32 * 4 :, -64 * 4 :]
    line = body[:, 8 * 4]
    inside = body[:, 8 * 4 + 1]
    assert not np.array_equal(line[:, :3], inside[:, :3])
    assert np.array_equal(body[:, 4 * 4 + 1, :3], inside[:, :3])  # no line at 4 px


def _counted(colors: int) -> np.ndarray:
    """Color ``k`` covers ``k + 1`` pixels, so the last color is the most used."""
    img = np.zeros((32, 64, 4), dtype=np.uint8)
    flat = img.reshape(-1, 4)
    start = 0
    for k in range(colors):
        flat[start : start + k + 1] = (k * 6, 255 - k * 6, 100, 255)
        start += k + 1
    return img


def test_top_colors_most_used_first_and_capped() -> None:
    entries = top_color_entries(_counted(30), limit=24)
    assert len(entries) == 25
    assert entries[0] == Color.from_rgba(29 * 6, 255 - 29 * 6, 100)
    assert entries[-1] == "+6"
    assert top_color_entries(_counted(5), limit=24)[-1] == Color.from_rgba(0, 255, 100)


def test_top_colors_count_semi_transparent_pixels() -> None:
    img = np.zeros((4, 4, 4), dtype=np.uint8)
    img[0, 0] = (10, 200, 10, 90)
    assert top_color_entries(img, limit=24) == [Color.from_rgba(10, 200, 10)]
    assert top_color_swatches(img, limit=24).shape[2] == 4


def test_entity_sheet_with_comparison_fits() -> None:
    mob = fake_mob()
    new = recolor(mob, [RecolorSpec(source=Color("#57a83a"), to=Color("#b0283a"))])
    rows = entity_panels(new)
    rows.append(comparison_row(mob, new))
    sheet = compose_sheet(rows)
    assert max(sheet.shape[:2]) <= 1024


def test_golden_entity_sheet(golden: object) -> None:
    mob = fake_mob()
    new = recolor(mob, [RecolorSpec(source=Color("#57a83a"), to=Color("#b0283a"))])
    rows = entity_panels(new)
    rows.append(comparison_row(mob, new))
    golden("preview/entity_sheet", compose_sheet(rows))  # type: ignore[operator]
