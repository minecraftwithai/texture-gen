"""inventory_slot (SPEC-009)."""

import numpy as np
import pytest

from fixtures.images import solid
from texture_gen.core.preview import SLOT_BG, SLOT_DARK, SLOT_LIGHT, inventory_slot
from texture_gen.errors import GenerationError


def test_slot_frame_and_item() -> None:
    item = np.zeros((16, 16, 4), dtype=np.uint8)
    item[4:12, 4:12] = (200, 40, 60, 255)
    out = inventory_slot(item, factor=2)
    assert out.shape == (36, 36, 4)
    assert np.all(out[..., 3] == 255)

    def texel(y: int, x: int) -> tuple[int, ...]:
        block = out[y * 2 : y * 2 + 2, x * 2 : x * 2 + 2, :3]
        assert np.all(block == block[0, 0])
        return tuple(int(v) for v in block[0, 0])

    assert texel(0, 5) == SLOT_DARK  # top border
    assert texel(5, 0) == SLOT_DARK  # left border
    assert texel(17, 5) == SLOT_LIGHT  # bottom border
    assert texel(5, 17) == SLOT_LIGHT  # right border
    assert texel(1 + 8, 1 + 8) == (200, 40, 60)  # item pixel (8, 8)
    assert texel(1 + 0, 1 + 0) == SLOT_BG  # transparent item pixel


def test_slot_default_factor() -> None:
    assert inventory_slot(solid(16, 16, (9, 9, 9))).shape == (144, 144, 4)


def test_slot_rejects_bad_factor() -> None:
    with pytest.raises(GenerationError, match="factor"):
        inventory_slot(solid(16, 16, (9, 9, 9)), factor=0)
