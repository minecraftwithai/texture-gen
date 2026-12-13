"""Tileable noise (periodic over the texture) and the quantile mapping from noise to ramp tones."""

from collections.abc import Sequence
from math import comb

import numpy as np
from numpy.typing import NDArray

type FloatGrid = NDArray[np.float64]

FIVE_TONE_WEIGHTS = (0.08, 0.22, 0.40, 0.22, 0.08)
"""Vanilla-like share of each tone (dark to light) with 5 tones: the middle one dominates."""


def _smoothstep(t: FloatGrid) -> FloatGrid:
    return t * t * (3.0 - 2.0 * t)


def _axis(size: int, cells: int) -> tuple[NDArray[np.intp], NDArray[np.intp], FloatGrid]:
    """Lattice indices (wrapping) and smoothed fractions of each pixel along one axis."""
    t = np.arange(size) * cells / size
    i0 = np.floor(t).astype(np.intp)
    return i0 % cells, (i0 + 1) % cells, _smoothstep(t - i0)


def value_noise(size: int, cells: int, rng: np.random.Generator) -> FloatGrid:
    """Smooth value noise in [0, 1], periodic over ``size`` (the lattice wraps every ``cells``).

    Args:
        size: Side of the output.
        cells: Lattice cells per side (1 gives a flat field).
        rng: Source of the lattice values.

    Returns:
        ``(size, size)`` float array.
    """
    lattice = rng.random((cells, cells))
    i0, i1, f = _axis(size, cells)
    rows = lattice[i0] * (1 - f)[:, None] + lattice[i1] * f[:, None]
    return np.asarray(rows[:, i0] * (1 - f)[None, :] + rows[:, i1] * f[None, :])


def fbm(
    size: int, cells: int, octaves: int, persistence: float, rng: np.random.Generator
) -> FloatGrid:
    """Fractal sum of :func:`value_noise` octaves, normalized to [0, 1]; periodic over ``size``.

    Octave ``k`` has ``cells·2^k`` cells (at most ``size``) and weight ``persistence^k``.
    """
    total = np.zeros((size, size))
    weight_sum = 0.0
    for k in range(octaves):
        weight = persistence**k
        total += weight * value_noise(size, min(cells * 2**k, size), rng)
        weight_sum += weight
    return np.asarray(total / weight_sum) if weight_sum > 0 else total


def worley(size: int, cells: int, rng: np.random.Generator) -> FloatGrid:
    """Cellular noise: distance to the nearest feature point, normalized to [0, 1].

    One random point per cell of a ``cells×cells`` grid; distances wrap around (toroidal).
    """
    offsets = rng.random((cells, cells, 2))
    grid = np.stack(np.meshgrid(np.arange(cells), np.arange(cells), indexing="ij"), axis=-1)
    points = ((grid + offsets) / cells).reshape(-1, 2)  # (y, x) in [0, 1)
    coords = (np.arange(size) + 0.5) / size
    yy, xx = np.meshgrid(coords, coords, indexing="ij")
    dy = np.abs(yy[..., None] - points[:, 0])
    dx = np.abs(xx[..., None] - points[:, 1])
    dy, dx = np.minimum(dy, 1 - dy), np.minimum(dx, 1 - dx)
    dist = np.sqrt(dy * dy + dx * dx).min(axis=-1)
    span = dist.max() - dist.min()
    return np.asarray((dist - dist.min()) / span) if span > 0 else np.zeros((size, size))


def tone_weights(tones: int) -> list[float]:
    """Share of pixels per tone, dark to light: :data:`FIVE_TONE_WEIGHTS` for 5, else binomial."""
    if tones == len(FIVE_TONE_WEIGHTS):
        return list(FIVE_TONE_WEIGHTS)
    raw = [comb(tones - 1, i) for i in range(tones)]
    return [r / sum(raw) for r in raw]


def to_levels(values: FloatGrid, weights: Sequence[float]) -> NDArray[np.intp]:
    """Map values to levels ``0..len(weights)-1`` by quantiles: the share per level is exact.

    Pixels are ranked by value (ties by position, row-major) and cut by the cumulative weights,
    so each level gets ``weight / sum(weights)`` of the pixels, within 1 px.

    Args:
        values: Any float array.
        weights: Positive weight of each level, lowest values first.

    Returns:
        Integer levels with the shape of ``values``.
    """
    flat = values.ravel()
    order = np.argsort(flat, kind="stable")
    cumulative = np.cumsum(weights) / float(np.sum(weights))
    bounds = np.concatenate([[0], np.rint(cumulative * flat.size).astype(np.intp)])
    bounds[-1] = flat.size
    levels = np.empty(flat.size, dtype=np.intp)
    for level in range(len(weights)):
        levels[order[bounds[level] : bounds[level + 1]]] = level
    return levels.reshape(values.shape)
