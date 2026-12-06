"""Cropping and squaring of the reference subject."""

import numpy as np

from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError


def autocrop(img: RGBAImage, padding_ratio: float = 0.0) -> RGBAImage:
    """Crop to the bounding box of the visible pixels (alpha >= 128), plus an optional margin.

    Args:
        img: RGBA image ``(H, W, 4)``.
        padding_ratio: Transparent margin on each side, as a fraction of the larger box side.

    Returns:
        The cropped (and padded) image.

    Raises:
        ReferenceImageError: If no pixel is visible.
    """
    visible = img[..., 3] >= ALPHA_THRESHOLD
    if not visible.any():
        msg = (
            "nothing is left after removing the background: the reference may be blank, or its "
            "background too close to the subject colors. Use a plain contrasting background, "
            "or set reference.background='none'"
        )
        raise ReferenceImageError(msg)
    rows = np.flatnonzero(visible.any(axis=1))
    cols = np.flatnonzero(visible.any(axis=0))
    cropped = img[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    margin = round(padding_ratio * max(cropped.shape[:2]))
    return np.pad(cropped, ((margin, margin), (margin, margin), (0, 0)))


def square_pad(img: RGBAImage) -> RGBAImage:
    """Center the image on a transparent square canvas whose side is its larger side."""
    height, width = img.shape[:2]
    side = max(height, width)
    top, left = (side - height) // 2, (side - width) // 2
    out = np.zeros((side, side, 4), dtype=np.uint8)
    out[top : top + height, left : left + width] = img
    return out


def center_square(img: RGBAImage) -> RGBAImage:
    """Crop the centered square whose side is the image's smaller side."""
    height, width = img.shape[:2]
    side = min(height, width)
    top, left = (height - side) // 2, (width - side) // 2
    return img[top : top + side, left : left + side].copy()
