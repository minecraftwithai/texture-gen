"""SPEC-026: previews of textures larger than their panel."""

import numpy as np
import pytest

from fixtures.images import solid
from texture_gen.core.preview import MAX_SHEET_SIDE, block_sheet, entity_sheet, item_sheet, zoom_to
from texture_gen.domain.types import Face


@pytest.mark.parametrize(
    ("side", "target", "copies", "label", "shown"),
    [
        (16, 256, 1, "×16", 16),
        (48, 256, 1, "×5", 48),
        (256, 256, 1, "×1", 256),
        (257, 256, 1, "1:2", 128),
        (1024, 256, 1, "1:4", 256),
        (128, 240, 3, "1:2", 64),
        (1, 256, 1, "×256", 1),
    ],
)
def test_zoom_fits_the_room(side: int, target: int, copies: int, label: str, shown: int) -> None:
    zoom = zoom_to(solid(side, side, (10, 20, 30)), target, copies)
    assert zoom.label == label
    assert zoom.image.shape[0] in {shown, shown + 1}
    assert zoom.image.shape[0] * zoom.factor * copies <= target


def test_reduced_texture_keeps_its_colors() -> None:
    img = np.random.default_rng(0).integers(0, 256, (600, 600, 4), dtype=np.uint8)
    small = zoom_to(img, 256).image
    np.testing.assert_array_equal(small, img[1::3, 1::3])


@pytest.mark.parametrize("size", [1, 24, 48, 100, 128, 200, 256, 512])
def test_every_sheet_fits_at_any_size(size: int) -> None:
    img = np.random.default_rng(size).integers(0, 256, (size, size, 4), dtype=np.uint8)
    img[..., 3] = 255
    faces = dict.fromkeys((Face.ALL, Face.TOP, Face.BOTTOM, Face.SIDE, Face.FRONT, Face.BACK), img)
    for sheet in (item_sheet(img), block_sheet(faces), entity_sheet(img)):
        assert max(sheet.shape[:2]) <= MAX_SHEET_SIDE
