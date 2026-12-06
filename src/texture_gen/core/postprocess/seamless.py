"""Make block textures tile without visible seams."""

from typing import Literal

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import oklab_to_srgb, srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD, quantize
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage

type SeamlessMethod = Literal["wrap_blend", "mirror_fix"]

SEAM_BAND = 2
"""Columns/rows on each side of a seam that ``wrap_blend`` mixes with their wrapped partner."""

_OPAQUE = 255
_CHANNEL_MAX = 255.0


def _blend_seam(
    lab: NDArray[np.float64], opaque: NDArray[np.bool_], axis: int
) -> NDArray[np.float64]:
    """Mix line ``d`` from the border with line ``n - 1 - d`` (weight 1/2 at the border, fading).

    Only pixels opaque on both sides are mixed, so transparent black never bleeds in.
    """
    lab, opaque = np.moveaxis(lab, axis, 0), np.moveaxis(opaque, axis, 0)
    n = lab.shape[0]
    out = lab.copy()
    band = min(SEAM_BAND, n // 2)
    for d in range(band):
        t = 0.5 * (1 - d / band)
        near, far = d, n - 1 - d
        both = (opaque[near] & opaque[far])[:, None]
        out[near] = np.where(both, (1 - t) * lab[near] + t * lab[far], lab[near])
        out[far] = np.where(both, (1 - t) * lab[far] + t * lab[near], lab[far])
    return np.moveaxis(out, 0, axis)


def _wrap_blend(img: RGBAImage, palette: Palette) -> RGBAImage:
    lab = srgb_to_oklab(img[..., :3]).astype(np.float64)
    opaque = img[..., 3] >= ALPHA_THRESHOLD
    lab = _blend_seam(_blend_seam(lab, opaque, axis=1), opaque, axis=0)
    rgba = np.zeros(img.shape, dtype=np.uint8)
    rgba[..., :3] = np.rint(oklab_to_srgb(lab) * _CHANNEL_MAX).astype(np.uint8)
    rgba[..., 3] = np.where(opaque, _OPAQUE, 0)
    return quantize(rgba, palette)


def make_seamless(
    img: RGBAImage, method: SeamlessMethod, palette: Palette | None = None
) -> RGBAImage:
    """Make the texture tile: the left/right and top/bottom borders continue each other.

    Args:
        img: RGBA image ``(H, W, 4)``.
        method: ``wrap_blend``: in OKLab, mix the ``SEAM_BAND`` lines next to each seam with
            their wrapped partner across it (weight 1/2 at the border, 1/4 on the next; x then
            y), then quantize to ``palette``. ``mirror_fix``: the last column and row become
            copies of the first ones (only colors already present).
        palette: Required by ``wrap_blend``.

    Returns:
        A new image with binary alpha and no colors outside the palette.

    Raises:
        ValueError: Unknown method, or ``wrap_blend`` without a palette.
    """
    if method == "mirror_fix":
        out = img.copy()
        out[:, -1] = out[:, 0]
        out[-1, :] = out[0, :]
        return out
    if method != "wrap_blend":
        msg = f"unknown seamless method {method!r}: use 'wrap_blend' or 'mirror_fix'"
        raise ValueError(msg)
    if palette is None:
        msg = "make_seamless('wrap_blend') needs the palette to snap the blended colors"
        raise ValueError(msg)
    return _wrap_blend(img, palette)
