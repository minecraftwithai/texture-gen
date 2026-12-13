"""Shared colors and small drawing helpers for the preview panels.

Previews are for display only: these grays are not texture colors, so the palette rules do not
apply to them (still, none of them is pure black or white).
"""

import numpy as np
from numpy.typing import ArrayLike, NDArray

from texture_gen.domain.types import RGBAImage
from texture_gen.errors import GenerationError

type RGB = tuple[int, int, int]

SHEET_BG: RGB = (43, 43, 43)
"""Background of sheets, margins and the area around the cube (#2b2b2b)."""
LABEL_COLOR: RGB = (220, 220, 220)
"""Text color of labels and coordinates (#dcdcdc)."""
CHECKER_LIGHT: RGB = (198, 198, 198)
"""Light square of the transparency checker (#c6c6c6)."""
CHECKER_DARK: RGB = (156, 156, 156)
"""Dark square of the transparency checker (#9c9c9c)."""
SLOT_BG: RGB = (139, 139, 139)
"""Inventory slot fill (#8b8b8b)."""
SLOT_DARK: RGB = (55, 55, 55)
"""Inventory slot top/left border (#373737)."""
SLOT_LIGHT: RGB = (232, 232, 232)
"""Inventory slot bottom/right border (#e8e8e8)."""

_MAX = 255


def check_rgba(img: RGBAImage, name: str = "image") -> None:
    """Raise :class:`GenerationError` unless ``img`` is a non-empty uint8 ``(H, W, 4)`` array."""
    rgba = img.ndim == 3 and img.shape[2] == 4  # noqa: PLR2004
    if not rgba or img.dtype != np.uint8 or 0 in img.shape[:2]:
        msg = (
            f"{name} must be an RGBA uint8 array (H, W, 4), got dtype {img.dtype} "
            f"and shape {img.shape}"
        )
        raise GenerationError(msg)


def check_positive(value: int, name: str) -> None:
    """Raise :class:`GenerationError` unless ``value`` is at least 1."""
    if value < 1:
        msg = f"{name} must be >= 1, got {value}"
        raise GenerationError(msg)


def canvas(height: int, width: int, rgb: RGB = SHEET_BG) -> RGBAImage:
    """A new opaque image filled with ``rgb``."""
    out = np.empty((height, width, 4), dtype=np.uint8)
    out[..., :3] = rgb
    out[..., 3] = _MAX
    return out


def over(img: RGBAImage, background: ArrayLike) -> NDArray[np.uint8]:
    """Alpha-composite ``img`` over an opaque ``background`` (RGB, broadcastable).

    Returns:
        The composited RGB, ``uint8`` ``(H, W, 3)``.
    """
    alpha = img[..., 3:4].astype(np.int32)
    bg = np.broadcast_to(np.asarray(background, dtype=np.int32), (*img.shape[:2], 3))
    rgb = (img[..., :3].astype(np.int32) * alpha + bg * (_MAX - alpha) + _MAX // 2) // _MAX
    return rgb.astype(np.uint8)


def opaque(rgb: NDArray[np.uint8]) -> RGBAImage:
    """Add a fully opaque alpha channel to an RGB array."""
    alpha = np.full((*rgb.shape[:2], 1), _MAX, dtype=np.uint8)
    return np.concatenate([rgb, alpha], axis=-1)


def paste(dst: RGBAImage, src: RGBAImage, y: int, x: int) -> None:
    """Alpha-composite ``src`` onto the opaque ``dst`` in place, top-left corner at ``(y, x)``.

    ``src`` must fit inside ``dst``.
    """
    h, w = src.shape[:2]
    region = dst[y : y + h, x : x + w]
    region[..., :3] = over(src, region[..., :3])
