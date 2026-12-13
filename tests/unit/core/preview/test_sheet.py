"""compose_sheet, item_sheet and block_sheet (SPEC-009): CA2 and CA5 (goldens)."""

import numpy as np
import pytest

from fixtures.images import gem_item, periodic_noise_block, solid
from texture_gen.core.color.presets import get_preset
from texture_gen.core.postprocess import apply_light, outline, remove_orphans
from texture_gen.core.preview import (
    MAX_SHEET_SIDE,
    SHEET_BG,
    Panel,
    block_panels,
    block_sheet,
    compose_sheet,
    item_panels,
    item_sheet,
    upscale,
)
from texture_gen.core.preview.sheet import GAP, LABEL_HEIGHT, PAD
from texture_gen.domain.types import Face, LightDirection
from texture_gen.errors import GenerationError

DIAMOND_PALETTE = get_preset("vanilla_diamond")
DIAMOND = tuple(c.to_hex() for c in DIAMOND_PALETTE.colors)
STONE_PALETTE = get_preset("vanilla_stone")
STONE = tuple(c.to_hex() for c in STONE_PALETTE.colors)
ALL_FACES = (Face.ALL, Face.TOP, Face.BOTTOM, Face.SIDE, Face.FRONT, Face.BACK)


def _noise(size: int, seed: int) -> np.ndarray:
    img = np.random.default_rng(seed).integers(0, 256, (size, size, 4), dtype=np.uint8)
    img[..., 3] = 255
    return img


# --- compose_sheet ---------------------------------------------------------------------------
def test_compose_places_panels_under_their_labels() -> None:
    a, b = solid(20, 30, (200, 10, 10)), solid(40, 10, (10, 200, 10))
    c = solid(5, 5, (10, 10, 200))
    sheet = compose_sheet([[Panel("A", a), Panel("B", b)], [Panel("C", c)]])
    row1 = LABEL_HEIGHT + 40
    assert sheet.shape == (2 * PAD + row1 + GAP + LABEL_HEIGHT + 5, 2 * PAD + 30 + GAP + 10, 4)
    assert np.all(sheet[..., 3] == 255)
    y = PAD + LABEL_HEIGHT
    np.testing.assert_array_equal(sheet[y : y + 20, PAD : PAD + 30], a)
    np.testing.assert_array_equal(sheet[y : y + 40, PAD + 30 + GAP : PAD + 40 + GAP], b)
    y2 = PAD + row1 + GAP + LABEL_HEIGHT
    np.testing.assert_array_equal(sheet[y2 : y2 + 5, PAD : PAD + 5], c)
    assert tuple(sheet[0, 0, :3]) == tuple(SHEET_BG)
    assert SHEET_BG != (0, 0, 0)


def test_compose_rejects_oversized_or_empty_sheets() -> None:
    big = solid(MAX_SHEET_SIDE, 10, (1, 2, 3))
    with pytest.raises(GenerationError, match=str(MAX_SHEET_SIDE)):
        compose_sheet([[Panel("BIG", big)]])
    with pytest.raises(GenerationError, match="panel"):
        compose_sheet([])
    with pytest.raises(GenerationError, match="panel"):
        compose_sheet([[]])


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(("size", "factor"), [(16, 16), (32, 8), (64, 4)])
def test_item_sheet_panels_and_size(size: int, factor: int) -> None:
    item = _noise(size, 1)
    rows = item_panels(item, DIAMOND_PALETTE)
    labels = [p.label for row in rows for p in row]
    assert labels == [f"PIXELS ×{factor}", f"SLOT ×{128 // size}", "PALETTE"]
    assert len(rows) == 1
    sheet = item_sheet(item, DIAMOND_PALETTE)
    assert max(sheet.shape[:2]) <= MAX_SHEET_SIDE


@pytest.mark.parametrize("size", [16, 32, 64])
def test_block_sheet_with_six_faces_fits(size: int) -> None:
    faces = {face: _noise(size, i) for i, face in enumerate(ALL_FACES)}
    rows = block_panels(faces)
    assert [len(r) for r in rows] == [3, 3, 3]
    labels = [p.label for row in rows for p in row]
    factor = 256 // size
    assert labels[:6] == [f"{f.value.upper()} ×{factor}" for f in ALL_FACES]
    assert labels[6:] == ["TILE 3×3", "CUBE", "PALETTE"]
    assert max(block_sheet(faces).shape[:2]) <= MAX_SHEET_SIDE


def test_block_sheet_single_face() -> None:
    rows = block_panels({Face.ALL: _noise(16, 0)})
    assert [[p.label for p in r] for r in rows] == [["ALL ×16"], ["TILE 3×3", "CUBE", "PALETTE"]]


def test_block_tiling_uses_the_side_face() -> None:
    side, top = _noise(16, 1), _noise(16, 2)
    rows = block_panels({Face.TOP: top, Face.SIDE: side})
    tile = rows[-1][0].image
    np.testing.assert_array_equal(tile[: 16 * 5, : 16 * 5], upscale(side, 5))


def test_block_faces_must_match() -> None:
    with pytest.raises(GenerationError, match="face"):
        block_panels({})
    with pytest.raises(GenerationError, match="same"):
        block_panels({Face.TOP: _noise(16, 0), Face.SIDE: _noise(32, 0)})


def test_sheets_are_deterministic() -> None:
    item = gem_item(DIAMOND)
    np.testing.assert_array_equal(
        item_sheet(item, DIAMOND_PALETTE), item_sheet(item.copy(), DIAMOND_PALETTE)
    )
    faces = {Face.ALL: periodic_noise_block(STONE, seed=2)}
    assert block_sheet(faces).tobytes() == block_sheet(faces).tobytes()


# --- CA5 (goldens) ---------------------------------------------------------------------------
def test_golden_item_sheet(golden: object) -> None:
    item = remove_orphans(gem_item(DIAMOND))
    item = outline(item, "darken_base", DIAMOND_PALETTE)
    item = apply_light(item, DIAMOND_PALETTE, LightDirection.TOP_LEFT)
    golden("preview/item_sheet", item_sheet(item, DIAMOND_PALETTE))  # type: ignore[operator]


def test_golden_block_sheet(golden: object) -> None:
    stone = periodic_noise_block(STONE, seed=7)
    golden("preview/stone_block_sheet", block_sheet({Face.ALL: stone}, STONE_PALETTE))  # type: ignore[operator]
