"""Voting strategies: ``mode`` (most frequent color per cell) and ``edge_aware``.

Each opaque pixel votes for a key: its palette index (with a palette) or its color bin (RGB with
16 levels per channel, without one). The most voted key wins the cell; ties go to the lowest key.
"""

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.quantize import quantize_indices
from texture_gen.core.downscale.base import (
    Grid,
    assemble,
    lightness,
    make_grid,
    mean_rgb,
    opaque_mask,
    register_downscaler,
)
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage

EDGE_LIGHTNESS_STEP = 0.08
"""OKLab L difference to a neighbor that makes a pixel an (internal) edge."""
EDGE_WEIGHT = 4
"""Votes of an edge pixel in ``edge_aware`` (other opaque pixels count 1)."""

_BIN_SHIFT = 4  # 256 / 16 levels per channel
_BIN_LEVELS = 16
_NO_WINNER = -1


def _vote_keys(img: RGBAImage, palette: Palette | None) -> tuple[NDArray[np.intp], int]:
    if palette is not None:
        return quantize_indices(img, palette).astype(np.intp), len(palette.colors)
    q = (img[..., :3] >> _BIN_SHIFT).astype(np.intp)
    return (q[..., 0] * _BIN_LEVELS + q[..., 1]) * _BIN_LEVELS + q[..., 2], _BIN_LEVELS**3


def _winners(
    cells: NDArray[np.intp],
    keys: NDArray[np.intp],
    weights: NDArray[np.intp],
    n_keys: int,
    n_cells: int,
) -> NDArray[np.intp]:
    """Key with the most weighted votes per cell (lowest key on ties); -1 if a cell has no votes."""
    combined, inverse = np.unique(cells.astype(np.int64) * n_keys + keys, return_inverse=True)
    votes = np.bincount(inverse.reshape(-1), weights=weights, minlength=len(combined))
    cell_of, key_of = np.divmod(combined, n_keys)
    order = np.lexsort((key_of, -votes, cell_of))
    cell_sorted = cell_of[order]
    first = np.ones(len(order), dtype=bool)
    first[1:] = cell_sorted[1:] != cell_sorted[:-1]
    winners = np.full(n_cells, _NO_WINNER, dtype=np.intp)
    winners[cell_sorted[first]] = key_of[order][first]
    return winners


def _downscale_by_vote(
    img: RGBAImage,
    grid: Grid,
    palette: Palette | None,
    opaque_cells: NDArray[np.bool_],
    weights: NDArray[np.intp] | None = None,
) -> RGBAImage:
    """Every opaque pixel votes (with ``weights``, default 1); the winner colors the cell."""
    voters = opaque_mask(img)
    keys, n_keys = _vote_keys(img, palette)
    vote_weights = np.ones(int(voters.sum()), dtype=np.intp) if weights is None else weights[voters]
    winners = _winners(grid.cell_id[voters], keys[voters], vote_weights, n_keys, grid.n_cells)
    if palette is not None:
        palette_rgb = np.array([c.rgba[:3] for c in palette.colors], dtype=np.uint8)
        rgb = palette_rgb[np.maximum(winners, 0)]
    else:
        in_winning_bin = voters & (keys == winners[grid.cell_id])
        rgb = mean_rgb(img, grid, in_winning_bin)
    return assemble(rgb, opaque_cells & (winners != _NO_WINNER), grid.size)


@register_downscaler("mode")
def mode(img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage:
    """Most frequent color per cell; the cell is transparent if more than half of it is.

    Args:
        img: RGBA image ``(H, W, 4)`` with ``H, W >= size``.
        size: Output side.
        palette: Allowed colors (pixels vote for their nearest one), or ``None`` (color bins).

    Returns:
        ``(size, size, 4)`` image with binary alpha.
    """
    grid = make_grid(img, size)
    opaque = opaque_mask(img)
    opaque_cells = 2 * grid.count(opaque) >= grid.counts
    return _downscale_by_vote(img, grid, palette, opaque_cells)


def edge_mask(img: RGBAImage, opaque: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Opaque pixels on the silhouette (a 4-neighbor is transparent) or on an internal line.

    Internal lines are where the OKLab lightness changes by at least ``EDGE_LIGHTNESS_STEP``
    from an opaque 4-neighbor. Outside the image does not count as transparent.
    """
    padded = np.pad(opaque, 1, mode="edge")
    neighbors_opaque = [padded[:-2, 1:-1], padded[2:, 1:-1], padded[1:-1, :-2], padded[1:-1, 2:]]
    silhouette = opaque & ~np.logical_and.reduce(neighbors_opaque)
    lum = np.pad(lightness(img), 1, mode="edge")
    center = lum[1:-1, 1:-1]
    neighbors_lum = [lum[:-2, 1:-1], lum[2:, 1:-1], lum[1:-1, :-2], lum[1:-1, 2:]]
    step = np.zeros(opaque.shape, dtype=np.float32)
    for n_lum, n_opaque in zip(neighbors_lum, neighbors_opaque, strict=True):
        step = np.maximum(step, np.where(n_opaque, np.abs(center - n_lum), 0.0))
    return np.asarray(silhouette | (opaque & (step >= EDGE_LIGHTNESS_STEP)), dtype=np.bool_)


@register_downscaler("edge_aware")
def edge_aware(img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage:
    """Like ``mode``, but edge pixels count ``EDGE_WEIGHT`` votes and 1/3 coverage keeps a cell.

    Preserves the silhouette, the outline color and thin lines (blade, grip), while thin colored
    parts (a guard, a pommel) keep their own color instead of turning into outline.

    Args:
        img: RGBA image ``(H, W, 4)`` with ``H, W >= size``.
        size: Output side.
        palette: Allowed colors (pixels vote for their nearest one), or ``None`` (color bins).

    Returns:
        ``(size, size, 4)`` image with binary alpha.
    """
    grid = make_grid(img, size)
    opaque = opaque_mask(img)
    weights = np.where(edge_mask(img, opaque), EDGE_WEIGHT, 1).astype(np.intp)
    opaque_cells = 3 * grid.count(opaque) >= grid.counts
    return _downscale_by_vote(img, grid, palette, opaque_cells, weights)
