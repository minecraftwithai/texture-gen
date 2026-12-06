"""Palette quantization: every opaque pixel becomes the nearest palette color in OKLab."""

from typing import Literal

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import srgb_to_oklab
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage

ALPHA_THRESHOLD = 128
"""Pixels with alpha below this are transparent."""
TRANSPARENT = -1
"""Index used for transparent pixels in :func:`quantize_indices`."""

_OPAQUE = 255
_CHUNK = 65_536


def nearest(points: NDArray[np.floating], centers: NDArray[np.floating]) -> NDArray[np.intp]:
    """Index of the nearest center (squared Euclidean distance) for each point.

    Args:
        points: ``(n, 3)`` OKLab colors.
        centers: ``(k, 3)`` OKLab colors.

    Returns:
        ``(n,)`` indices into ``centers``; ties go to the lowest index.
    """
    out = np.empty(len(points), dtype=np.intp)
    for start in range(0, len(points), _CHUNK):
        chunk = points[start : start + _CHUNK]
        dist = np.sum((chunk[:, None, :] - centers[None, :, :]) ** 2, axis=-1)
        out[start : start + _CHUNK] = np.argmin(dist, axis=1)
    return out


def _palette_rgb(palette: Palette) -> NDArray[np.uint8]:
    return np.array([color.rgba[:3] for color in palette.colors], dtype=np.uint8)


def quantize_indices(img: RGBAImage, palette: Palette) -> NDArray[np.int16]:
    """Map each pixel to the index of its nearest color in ``palette.colors``.

    Args:
        img: RGBA image ``(H, W, 4)``.
        palette: Allowed colors (their alpha is ignored).

    Returns:
        ``int16`` array ``(H, W)``: index into ``palette.colors``, or ``-1`` where alpha < 128.
    """
    indices = np.full(img.shape[:2], TRANSPARENT, dtype=np.int16)
    opaque = img[..., 3] >= ALPHA_THRESHOLD
    pixels = img[opaque][:, :3]
    if pixels.size == 0:
        return indices
    uniques, inverse = np.unique(pixels, axis=0, return_inverse=True)
    palette_lab = srgb_to_oklab(_palette_rgb(palette))
    labels = nearest(srgb_to_oklab(uniques), palette_lab)
    indices[opaque] = labels[inverse.reshape(-1)]
    return indices


def quantize(img: RGBAImage, palette: Palette, dither: Literal["none"] = "none") -> RGBAImage:
    """Snap every opaque pixel to the nearest palette color (OKLab); alpha becomes 0 or 255.

    Args:
        img: RGBA image ``(H, W, 4)``.
        palette: Allowed colors (output is always opaque palette RGB).
        dither: Only ``"none"`` in v1: Minecraft-style textures do not dither.

    Returns:
        New ``uint8`` image ``(H, W, 4)``; transparent pixels are ``(0, 0, 0, 0)``.

    Raises:
        ValueError: If ``dither`` is not ``"none"``.
    """
    if dither != "none":
        msg = f"dither={dither!r} is not supported: use 'none'"
        raise ValueError(msg)
    indices = quantize_indices(img, palette)
    colors = np.concatenate(
        [_palette_rgb(palette), np.full((len(palette.colors), 1), _OPAQUE, dtype=np.uint8)], axis=1
    )
    out = np.zeros((*img.shape[:2], 4), dtype=np.uint8)
    mask = indices != TRANSPARENT
    out[mask] = colors[indices[mask]]
    return out
