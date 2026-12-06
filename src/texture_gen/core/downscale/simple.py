"""Baseline strategies: ``nearest`` (cell center) and ``box`` (OKLab mean per cell)."""

import numpy as np

from texture_gen.core.color.quantize import ALPHA_THRESHOLD, quantize
from texture_gen.core.downscale.base import (
    assemble,
    cell_edges,
    check_size,
    make_grid,
    mean_rgb,
    opaque_mask,
    register_downscaler,
)
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage


@register_downscaler("nearest")
def nearest(img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage:
    """Take the pixel at the center of each cell (alpha >= 128 is opaque); quantize if a palette.

    Args:
        img: RGBA image ``(H, W, 4)`` with ``H, W >= size``.
        size: Output side.
        palette: Allowed colors, or ``None`` to keep the sampled colors.

    Returns:
        ``(size, size, 4)`` image with binary alpha.
    """
    check_size(img, size)
    ys, xs = (cell_edges(n, size) for n in img.shape[:2])
    centers_y = (ys[:-1] + ys[1:] - 1) // 2
    centers_x = (xs[:-1] + xs[1:] - 1) // 2
    sample = img[np.ix_(centers_y, centers_x)].reshape(-1, 4)
    out = assemble(sample[:, :3], sample[:, 3] >= ALPHA_THRESHOLD, size)
    return out if palette is None else quantize(out, palette)


@register_downscaler("box")
def box(img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage:
    """Average each cell: opaque if the mean alpha is >= 128, color = OKLab mean of opaque pixels.

    Args:
        img: RGBA image ``(H, W, 4)`` with ``H, W >= size``.
        size: Output side.
        palette: Allowed colors; the averaged result is quantized to it.

    Returns:
        ``(size, size, 4)`` image with binary alpha.
    """
    grid = make_grid(img, size)
    alpha_sum = np.bincount(
        grid.cell_id.ravel(), weights=img[..., 3].ravel(), minlength=grid.n_cells
    )
    opaque_cells = alpha_sum >= ALPHA_THRESHOLD * grid.counts
    out = assemble(mean_rgb(img, grid, opaque_mask(img)), opaque_cells, size)
    return out if palette is None else quantize(out, palette)
