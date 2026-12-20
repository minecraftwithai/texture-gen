"""The "used palette" panel: one swatch per color in the texture, with its hex digits."""

import math

import numpy as np

from texture_gen.core.color.oklab import srgb_to_oklab
from texture_gen.core.preview.canvas import RGB, SHEET_BG, canvas, check_rgba, paste
from texture_gen.core.preview.font import render_text, text_size
from texture_gen.domain.color import Color, Palette
from texture_gen.domain.types import RGBAImage

SWATCH = 16
"""Side of a color square, in pixels."""
PER_COLUMN = 16
"""Swatches per column; more colors open a new column."""
MAX_SWATCHES = 64
"""At most this many entries; past it, the last one says how many colors were left out."""
TOP_COLORS = 24
"""Colors listed by :func:`top_color_swatches` (entity previews, SPEC-017)."""
TEXT_SCALE = 2
BORDER: RGB = (90, 90, 90)
_FRAME = SWATCH + 2
_TEXT_GAP = 4
_ROW_GAP = 4
_COLUMN_GAP = 8
_OPAQUE_MIN = 128


def used_colors(img: RGBAImage, palette: Palette | None = None) -> list[Color]:
    """The distinct colors of the opaque pixels (alpha >= 128), in display order.

    Args:
        img: RGBA image.
        palette: When given, its colors come first in palette order (ramp by ramp, dark to
            light); colors outside it follow.

    Returns:
        Colors ordered by palette position, then by OKLab lightness (ties by RGB).
    """
    check_rgba(img)
    pixels = img[img[..., 3] >= _OPAQUE_MIN][:, :3]
    rgb = np.unique(pixels, axis=0)
    if len(rgb) == 0:
        return []
    lightness = srgb_to_oklab(rgb)[:, 0]
    position = {c.rgba[:3]: i for i, c in enumerate(palette.colors)} if palette else {}
    unplaced = len(position)
    values = [(int(r), int(g), int(b)) for r, g, b in rgb]

    def key(i: int) -> tuple[int, float, tuple[int, int, int]]:
        return position.get(values[i], unplaced), float(lightness[i]), values[i]

    return [Color.from_rgba(*values[i]) for i in sorted(range(len(rgb)), key=key)]


def palette_swatches(img: RGBAImage, palette: Palette | None = None) -> RGBAImage:
    """Draw the colors of :func:`used_colors` as framed swatches with their hex codes.

    Up to :data:`PER_COLUMN` swatches per column; past :data:`MAX_SWATCHES` colors, the last entry
    reads ``+N`` (colors not shown). An image with no opaque pixel gives a small "NONE" panel.

    Args:
        img: RGBA image.
        palette: Optional palette that sets the order (see :func:`used_colors`).

    Returns:
        An opaque image.
    """
    colors = used_colors(img, palette)
    entries: list[Color | str] = list(colors)
    if len(colors) > MAX_SWATCHES:
        entries = [*colors[: MAX_SWATCHES - 1], f"+{len(colors) - MAX_SWATCHES + 1}"]
    return _draw_entries(entries)


def top_color_entries(img: RGBAImage, limit: int = TOP_COLORS) -> list[Color | str]:
    """The ``limit`` most used visible colors (alpha > 0), then ``"+N"`` for the colors left out.

    Args:
        img: RGBA image (e.g. an entity atlas, whose colors are many and partly transparent).
        limit: Colors to list, at least 1.

    Returns:
        Colors by pixel count, most used first (ties by hex), and a final ``"+N"`` if any are left.
    """
    check_rgba(img)
    pixels = img[img[..., 3] > 0][:, :3]
    if len(pixels) == 0:
        return []
    values, counts = np.unique(pixels, axis=0, return_counts=True)
    colors = [Color.from_rgba(*(int(c) for c in value)) for value in values]
    order = sorted(range(len(colors)), key=lambda i: (-int(counts[i]), colors[i].to_hex()))
    entries: list[Color | str] = [colors[i] for i in order[:limit]]
    if len(colors) > limit:
        entries.append(f"+{len(colors) - limit}")
    return entries


def top_color_swatches(img: RGBAImage, limit: int = TOP_COLORS) -> RGBAImage:
    """Draw :func:`top_color_entries` as framed swatches with their hex codes.

    Returns:
        An opaque image (a small "NONE" panel when no pixel is visible).
    """
    return _draw_entries(top_color_entries(img, limit))


def _draw_entries(entries: list[Color | str]) -> RGBAImage:
    """Swatches (or ``"+N"`` text) in columns of :data:`PER_COLUMN`; "NONE" when empty."""
    if not entries:
        text = render_text("NONE", TEXT_SCALE)
        out = canvas(text.shape[0], text.shape[1], SHEET_BG)
        paste(out, text, 0, 0)
        return out

    text_h, text_w = text_size("RRGGBB", TEXT_SCALE)
    column_w = _FRAME + _TEXT_GAP + text_w
    pitch = _FRAME + _ROW_GAP
    columns = math.ceil(len(entries) / PER_COLUMN)
    rows = min(len(entries), PER_COLUMN)
    out = canvas(
        rows * pitch - _ROW_GAP, columns * (column_w + _COLUMN_GAP) - _COLUMN_GAP, SHEET_BG
    )
    for i, entry in enumerate(entries):
        x, y = (i // PER_COLUMN) * (column_w + _COLUMN_GAP), (i % PER_COLUMN) * pitch
        text_y = y + (_FRAME - text_h) // 2
        if isinstance(entry, str):
            paste(out, render_text(entry, TEXT_SCALE), text_y, x)
            continue
        out[y : y + _FRAME, x : x + _FRAME, :3] = BORDER
        out[y + 1 : y + 1 + SWATCH, x + 1 : x + 1 + SWATCH, :3] = entry.rgba[:3]
        hex_digits = entry.to_hex()[1:]  # no "#": at 3x5 it reads like an "H"
        paste(out, render_text(hex_digits, TEXT_SCALE), text_y, x + _FRAME + _TEXT_GAP)
    return out
