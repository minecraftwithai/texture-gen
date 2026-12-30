"""Keep partial transparency out of the way of the post-processing (SPEC-027)."""

import numpy as np

from texture_gen.domain.types import RGBAImage

_OPAQUE = 255


def solid(img: RGBAImage) -> RGBAImage:
    """``img`` with every visible pixel (alpha > 0) fully opaque and the others empty."""
    out = img.copy()
    visible = img[..., 3] > 0
    out[visible, 3] = _OPAQUE
    out[~visible] = 0
    return out


def with_alpha_of(img: RGBAImage, original: RGBAImage) -> RGBAImage:
    """``img`` with the alpha ``original`` had, where both are visible.

    Pixels that did not exist in ``original`` (an outline) stay as they are.
    """
    out = img.copy()
    both = (img[..., 3] > 0) & (original[..., 3] > 0)
    out[both, 3] = original[both, 3]
    return np.asarray(out)
