"""Preview sheet of a reference analysis: the image, the group map and numbered swatches."""

import numpy as np

from texture_gen.core.preview.canvas import SHEET_BG, canvas, paste
from texture_gen.core.preview.font import render_text, text_size
from texture_gen.core.preview.sheet import Panel, compose_sheet
from texture_gen.core.preview.upscale import upscale
from texture_gen.core.reference.clusters import BACKGROUND, Clusters
from texture_gen.domain.types import RGBAImage

DISPLAY_SIDE = 192
"""Side the image and the group map are shown at (about)."""
SWATCH = 20
TEXT_SCALE = 2
ROW_GAP = 4


def fit_display(img: RGBAImage, side: int = DISPLAY_SIDE) -> RGBAImage:
    """Nearest-neighbor resize so the longest side is about ``side`` (pixels stay crisp)."""
    longest = max(img.shape[:2])
    if longest > side:
        rows = (np.arange(img.shape[0] * side // longest) * longest) // side
        cols = (np.arange(img.shape[1] * side // longest) * longest) // side
        return np.asarray(img[np.ix_(rows, cols)])
    return upscale(img, max(1, side // longest), checker=False)


def group_map(clusters: Clusters) -> RGBAImage:
    """The labels painted with their group colors (transparent background)."""
    out = np.zeros((*clusters.labels.shape, 4), dtype=np.uint8)
    for index, color in enumerate(clusters.colors):
        out[clusters.labels == index] = color.rgba
    out[clusters.labels == BACKGROUND, 3] = 0
    return out


def group_swatches(clusters: Clusters) -> RGBAImage:
    """One row per group: a swatch, then ``REF:N RRGGBB share%`` (the font has capitals only)."""
    rows = [
        render_text(f"REF:{i} {c.to_hex()[1:].upper()} {round(100 * s)}%", TEXT_SCALE)
        for i, (c, s) in enumerate(zip(clusters.colors, clusters.shares, strict=True))
    ] or [render_text("NONE", TEXT_SCALE)]
    text_w = max(r.shape[1] for r in rows)
    row_h = max(SWATCH, text_size("0", TEXT_SCALE)[0])
    out = canvas(len(rows) * (row_h + ROW_GAP), SWATCH + ROW_GAP * 2 + text_w, SHEET_BG)
    for i, text in enumerate(rows):
        y = i * (row_h + ROW_GAP)
        if i < len(clusters.colors):
            out[y : y + SWATCH, :SWATCH, :3] = clusters.colors[i].rgba[:3]
        paste(out, text, y + (row_h - text.shape[0]) // 2, SWATCH + ROW_GAP * 2)
    return out


def analysis_sheet(prepared: RGBAImage, clusters: Clusters) -> RGBAImage:
    """``IMAGE | GROUPS | COLORS``: what ``analyze_reference`` shows the Claude."""
    return compose_sheet(
        [
            [
                Panel("IMAGE", upscale(fit_display(prepared), 1)),
                Panel("GROUPS", upscale(fit_display(group_map(clusters)), 1)),
                Panel("COLORS", group_swatches(clusters)),
            ]
        ]
    )
