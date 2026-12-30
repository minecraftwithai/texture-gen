"""Tileable noise (periodic over the texture), for materials with ``pattern='noise'``."""

import numpy as np
from numpy.typing import NDArray

type FloatGrid = NDArray[np.float64]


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
