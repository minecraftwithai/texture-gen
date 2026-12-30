"""Enlarged texture with a pixel grid and coordinates, so Claude can name pixels in a patch."""

import math

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.preview.canvas import SHEET_BG, canvas, check_positive, check_rgba, paste
from texture_gen.core.preview.font import render_text, text_size
from texture_gen.core.preview.upscale import upscale
from texture_gen.domain.types import RGBAImage

MIN_LINE_FACTOR = 4
"""Below this zoom grid lines would hide the texture, so they are not drawn."""
LABEL_PAD = 2
"""Blank pixels around the coordinate labels."""
MIN_LABEL_GAP = 4
"""Below this space between neighbor x labels they are staggered on two rows (even/odd)."""
_LUMA = np.array([0.299, 0.587, 0.114])
_LUMA_MID = 128
_LIGHTEN = 0.4
_DARKEN = 0.6


def _contrast(rgb: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Lighten dark pixels and darken light ones, so a line shows over any color."""
    values = rgb.astype(np.float64)
    dark = (values @ _LUMA < _LUMA_MID)[..., None]
    out = np.where(dark, values + (255 - values) * _LIGHTEN, values * _DARKEN)
    return np.rint(out).astype(np.uint8)


def _label_layout(cells: int, factor: int, every: int = 1) -> tuple[int, int]:
    """``(text scale, step between labeled cells)`` so the widest label fits with 1 px to spare.

    Scale 2 needs the label to fit the cell in width and height; scale 1 only in width (a taller
    label is clamped to the margin).
    """
    height, widest = text_size(str((cells - 1) * every))
    if 2 * max(widest, height) <= factor - 1:
        return 2, 1
    if widest <= factor - 1:
        return 1, 1
    return 1, math.ceil((widest + 1) / factor)


def pixel_grid_overlay(img: RGBAImage, factor: int, every: int = 1) -> RGBAImage:
    """Enlarge ``img`` and add a 1 px grid plus x (top) and y (left) pixel indices.

    Grid lines run along the first row and column of every cell (only from ``factor`` 4 up).
    Labels ``0 … N-1`` are centered on their cell; at scale 2 when they fit, else 1, and when
    even that does not fit only every ``step``-th cell is labeled (0 always). When neighbor x
    labels would be less than :data:`MIN_LABEL_GAP` apart, they alternate between two rows.

    Args:
        img: RGBA image ``(H, W, 4)``.
        factor: Integer zoom, at least 1.
        every: Texture pixels per pixel of ``img`` (a reduced texture); labels count them.

    Returns:
        An opaque image: the enlarged texture with label margins on the top and left.

    Raises:
        GenerationError: If ``img`` is not RGBA or ``factor < 1``.
    """
    check_rgba(img)
    check_positive(factor, "factor")
    h, w = img.shape[:2]
    body = upscale(img, factor)
    if factor >= MIN_LINE_FACTOR:
        lines = np.zeros(body.shape[:2], dtype=bool)
        lines[::factor, :] = True
        lines[:, ::factor] = True
        body[lines, :3] = _contrast(body[lines, :3])

    scale, step = _label_layout(max(h, w), factor, every)
    text_h, _ = text_size("0", scale)
    _, widest_x = text_size(str((w - 1) * every), scale)
    _, widest_y = text_size(str((h - 1) * every), scale)
    x_rows = 2 if step * factor - widest_x < MIN_LABEL_GAP else 1
    top = x_rows * (text_h + LABEL_PAD) + LABEL_PAD
    left = widest_y + 2 * LABEL_PAD
    out = canvas(top + h * factor, left + w * factor, SHEET_BG)
    out[top:, left:] = body
    for i, k in enumerate(range(0, w, step)):
        label = render_text(str(k * every), scale)
        x = min(left + k * factor + (factor - label.shape[1]) // 2, out.shape[1] - label.shape[1])
        paste(out, label, LABEL_PAD + (i % x_rows) * (text_h + LABEL_PAD), x)
    for k in range(0, h, step):
        label = render_text(str(k * every), scale)
        y = top + k * factor + (factor - label.shape[0]) // 2
        y = min(max(y, top), out.shape[0] - label.shape[0])
        paste(out, label, y, left - LABEL_PAD - label.shape[1])
    return out


def atlas_grid_overlay(img: RGBAImage, factor: int, step: int = 8, every: int = 1) -> RGBAImage:
    """Enlarge an atlas (entity texture) with a grid every ``step`` pixels and their coordinates.

    Unlike :func:`pixel_grid_overlay` (one line per pixel), lines run only along multiples of
    ``step`` texture pixels, and the labels are those multiples: ``0, 8, 16 …`` on the top (x) and
    the left (y). Their text scale is 2 when the widest label fits in ``step * factor`` pixels.

    Args:
        img: RGBA image ``(H, W, 4)``, any width and height.
        factor: Integer zoom, at least 1.
        step: Pixels of ``img`` between grid lines, at least 1.
        every: Texture pixels per pixel of ``img`` (a reduced atlas); labels count them.

    Returns:
        An opaque image: the enlarged atlas with label margins on the top and left.

    Raises:
        GenerationError: If ``img`` is not RGBA or ``factor``/``step`` is below 1.
    """
    check_rgba(img)
    check_positive(factor, "factor")
    check_positive(step, "step")
    h, w = img.shape[:2]
    body = upscale(img, factor)
    pitch = step * factor
    lines = np.zeros(body.shape[:2], dtype=bool)
    lines[::pitch, :] = True
    lines[:, ::pitch] = True
    body[lines, :3] = _contrast(body[lines, :3])

    widest_text = str(max(0, (max(h, w) - 1) // step * step) * every)
    scale = 2 if text_size(widest_text, 2)[1] + LABEL_PAD <= pitch else 1
    text_h, _ = text_size("0", scale)
    _, widest_y = text_size(str((h - 1) // step * step * every), scale)
    top = text_h + 2 * LABEL_PAD
    left = widest_y + 2 * LABEL_PAD
    out = canvas(top + h * factor, left + w * factor, SHEET_BG)
    out[top:, left:] = body
    for k in range(0, w, step):
        label = render_text(str(k * every), scale)
        x = min(left + k * factor, out.shape[1] - label.shape[1])
        paste(out, label, LABEL_PAD, x)
    for k in range(0, h, step):
        label = render_text(str(k * every), scale)
        y = min(top + k * factor, out.shape[0] - label.shape[0])
        paste(out, label, y, left - LABEL_PAD - label.shape[1])
    return out
