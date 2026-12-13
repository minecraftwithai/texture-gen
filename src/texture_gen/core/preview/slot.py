"""Item shown in an inventory-style slot."""

import numpy as np

from texture_gen.core.preview.canvas import (
    SLOT_BG,
    SLOT_DARK,
    SLOT_LIGHT,
    check_positive,
    check_rgba,
    opaque,
    over,
)
from texture_gen.core.preview.upscale import upscale
from texture_gen.domain.types import RGBAImage

DEFAULT_SLOT_FACTOR = 8


def inventory_slot(img: RGBAImage, factor: int = DEFAULT_SLOT_FACTOR) -> RGBAImage:
    """Put the item in a gray slot with a 1 px bevel, then enlarge it.

    The slot is the item size plus a 1 px border: dark on the top/left, light on the bottom/right.
    Transparent item pixels show the slot fill.

    Args:
        img: Item, RGBA ``(H, W, 4)``.
        factor: Integer zoom, at least 1.

    Returns:
        An opaque image ``((H+2)·factor, (W+2)·factor, 4)``.

    Raises:
        GenerationError: If ``img`` is not RGBA or ``factor < 1``.
    """
    check_rgba(img)
    check_positive(factor, "factor")
    h, w = img.shape[:2]
    slot = np.empty((h + 2, w + 2, 3), dtype=np.uint8)
    slot[...] = SLOT_BG
    slot[0, :], slot[:, 0] = SLOT_DARK, SLOT_DARK
    slot[-1, :], slot[:, -1] = SLOT_LIGHT, SLOT_LIGHT
    slot[0, -1], slot[-1, 0] = SLOT_BG, SLOT_BG
    slot[1:-1, 1:-1] = over(img, np.array(SLOT_BG))
    return upscale(opaque(slot), factor, checker=False)
