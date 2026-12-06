"""Inner 1 px outline around the item silhouette."""

from collections import Counter
from typing import Literal

import numpy as np

from texture_gen.core.color.quantize import ALPHA_THRESHOLD, quantize_indices
from texture_gen.core.postprocess.ramps import NO_RAMP, ramp_index
from texture_gen.domain.color import Color, Palette
from texture_gen.domain.types import RGBAImage

type OutlineMode = Literal["none", "darken_base", "single"]

_OPAQUE = 255
_MODES = ("none", "darken_base", "single")
_DIRECTIONS = ((-1, 0), (0, -1), (0, 1), (1, 0))


def silhouette_edge(img: RGBAImage) -> np.ndarray:
    """Opaque pixels with a transparent 4-neighbor or on the canvas border."""
    opaque = img[..., 3] >= ALPHA_THRESHOLD
    padded = np.pad(opaque, 1, constant_values=False)
    enclosed = padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:]
    return np.asarray(opaque & ~enclosed, dtype=np.bool_)


def _darken_base(img: RGBAImage, edge: np.ndarray, palette: Palette) -> RGBAImage:
    index = ramp_index(palette)
    colors = quantize_indices(img, palette).astype(np.intp)
    ramps = np.where(colors >= 0, index.ramp_of[np.maximum(colors, 0)], NO_RAMP)
    inner_ramps = np.where(edge, NO_RAMP, ramps)
    height, width = ramps.shape
    out = img.copy()
    for y, x in np.argwhere(edge):
        around = [
            int(inner_ramps[y + dy, x + dx])
            for dy, dx in _DIRECTIONS
            if 0 <= y + dy < height and 0 <= x + dx < width and inner_ramps[y + dy, x + dx] >= 0
        ]
        if around:
            counts = Counter(around)
            ramp = max(counts, key=lambda r: (counts[r], -r))
        else:
            ramp = int(ramps[y, x])
        out[y, x] = index.rgba[index.table[ramp, 0]]
    return out


def outline(
    img: RGBAImage,
    mode: OutlineMode,
    palette: Palette | None = None,
    color: Color | None = None,
) -> RGBAImage:
    """Paint the outermost opaque pixels of the silhouette (inner 1 px outline, same size).

    Args:
        img: RGBA image ``(H, W, 4)`` with binary alpha.
        mode: ``none`` (copy), ``darken_base`` (darkest tone of the ramp of the inner neighbors,
            majority, ties to the lowest ramp; the pixel's own ramp if it has no inner neighbor)
            or ``single`` (``color``, made opaque).
        palette: Required by ``darken_base``.
        color: Required by ``single``.

    Returns:
        A new image; only silhouette pixels change.

    Raises:
        ValueError: Unknown mode, or the palette/color the mode needs is missing.
    """
    if mode not in _MODES:
        msg = f"unknown outline mode {mode!r}: use 'none', 'darken_base' or 'single'"
        raise ValueError(msg)
    if mode == "none":
        return img.copy()
    edge = silhouette_edge(img)
    if mode == "single":
        if color is None:
            msg = "outline='single' needs a color (post.outline_color)"
            raise ValueError(msg)
        out = img.copy()
        out[edge] = (*color.rgba[:3], _OPAQUE)
        return out
    if palette is None:
        msg = "outline='darken_base' needs the palette to find the darkest tone of each ramp"
        raise ValueError(msg)
    return _darken_base(img, edge, palette)
