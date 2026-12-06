"""Where each palette color sits in its ramp, and 4-neighbor views of 2D maps.

Shared by the post-processing steps that move along a ramp (outline, light).
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.color import Palette

NO_RAMP = -1
"""Ramp id of transparent (or out-of-canvas) pixels."""

_OPAQUE = 255

type IntMap = NDArray[np.intp]


@dataclass(frozen=True)
class RampIndex:
    """Ramp position of every color of ``palette.colors`` (first occurrence wins).

    Attributes:
        rgba: ``(n_colors, 4)`` opaque RGBA of ``palette.colors``.
        ramp_of: Ramp id of each color.
        level_of: Level of each color inside its ramp (0 is the darkest).
        table: ``(n_ramps, max_len)`` color index at ``[ramp, level]``, -1 past the ramp end.
        lengths: Number of levels of each ramp.
    """

    rgba: NDArray[np.uint8]
    ramp_of: IntMap
    level_of: IntMap
    table: IntMap
    lengths: IntMap

    def color_at(self, ramp: IntMap, level: IntMap) -> IntMap:
        """Color index at ``level`` of ``ramp``, with the level clipped to the ramp ends."""
        clipped = np.clip(level, 0, self.lengths[ramp] - 1)
        return np.asarray(self.table[ramp, clipped], dtype=np.intp)


def ramp_index(palette: Palette) -> RampIndex:
    """Index the ramps of ``palette`` by color (as ``quantize_indices`` numbers them)."""
    colors = palette.colors
    position = {color: i for i, color in enumerate(colors)}
    ramp_of = np.full(len(colors), NO_RAMP, dtype=np.intp)
    level_of = np.zeros(len(colors), dtype=np.intp)
    lengths = np.array([len(ramp) for ramp in palette.ramps], dtype=np.intp)
    table = np.full((len(palette.ramps), int(lengths.max())), -1, dtype=np.intp)
    for r, ramp in enumerate(palette.ramps):
        for level, color in enumerate(ramp):
            index = position[color]
            table[r, level] = index
            if ramp_of[index] == NO_RAMP:
                ramp_of[index], level_of[index] = r, level
    rgba = np.array([(*c.rgba[:3], _OPAQUE) for c in colors], dtype=np.uint8)
    return RampIndex(rgba=rgba, ramp_of=ramp_of, level_of=level_of, table=table, lengths=lengths)


def neighbor(values: IntMap, dy: int, dx: int, *, wrap: bool, fill: int = NO_RAMP) -> IntMap:
    """``out[y, x] = values[y + dy, x + dx]``; outside the canvas wraps around or is ``fill``."""
    if wrap:
        return np.roll(values, (-dy, -dx), axis=(0, 1))
    padded = np.pad(values, 1, constant_values=fill)
    height, width = values.shape
    return padded[1 + dy : 1 + dy + height, 1 + dx : 1 + dx + width]
