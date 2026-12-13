"""Nearest-neighbor enlargement with a transparency checker, and n×n tiling."""

import numpy as np

from texture_gen.core.preview.canvas import (
    CHECKER_DARK,
    CHECKER_LIGHT,
    check_positive,
    check_rgba,
    opaque,
    over,
)
from texture_gen.domain.types import RGBAImage


def upscale(img: RGBAImage, factor: int, *, checker: bool = True) -> RGBAImage:
    """Enlarge ``img`` by ``factor`` with nearest neighbor, over a checker that shows transparency.

    Each checker square is one texel, so every ``factor×factor`` block has a single color, even
    for transparent pixels. Semi-transparent pixels are blended with their square.

    Args:
        img: RGBA image ``(H, W, 4)``.
        factor: Integer zoom, at least 1.
        checker: Draw the checker; ``False`` uses the dark checker gray as a flat background.

    Returns:
        An opaque image ``(H·factor, W·factor, 4)``.

    Raises:
        GenerationError: If ``img`` is not RGBA or ``factor < 1``.
    """
    check_rgba(img)
    check_positive(factor, "factor")
    if checker:
        yy, xx = np.indices(img.shape[:2])
        light = ((yy + xx) % 2 == 0)[..., None]
        background = np.where(light, np.array(CHECKER_LIGHT), np.array(CHECKER_DARK))
    else:
        background = np.array(CHECKER_DARK)
    flat = opaque(over(img, background))
    return np.repeat(np.repeat(flat, factor, axis=0), factor, axis=1)


def tile_grid(img: RGBAImage, n: int = 3, factor: int = 1) -> RGBAImage:
    """Repeat ``img`` n×n (to show how it tiles), then :func:`upscale` it.

    Args:
        img: RGBA image ``(H, W, 4)``.
        n: Copies per side, at least 1.
        factor: Integer zoom, at least 1.

    Returns:
        An opaque image ``(n·H·factor, n·W·factor, 4)``.

    Raises:
        GenerationError: If ``img`` is not RGBA, ``n < 1`` or ``factor < 1``.
    """
    check_rgba(img)
    check_positive(n, "n")
    return upscale(np.tile(img, (n, n, 1)), factor)
