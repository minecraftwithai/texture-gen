"""Edge cleanup after background removal."""

import numpy as np

from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.domain.types import RGBAImage

_OPAQUE = 255


def clean_fringe(img: RGBAImage, threshold: int = ALPHA_THRESHOLD) -> RGBAImage:
    """Remove the semi-transparent fringe: alpha becomes 0 or 255, transparent RGB becomes 0.

    Args:
        img: RGBA image ``(H, W, 4)``.
        threshold: Pixels with alpha >= threshold become opaque; the rest transparent.

    Returns:
        A new image with binary alpha.
    """
    opaque = img[..., 3] >= threshold
    out = img.copy()
    out[..., 3] = np.where(opaque, _OPAQUE, 0)
    out[~opaque] = 0
    return out
