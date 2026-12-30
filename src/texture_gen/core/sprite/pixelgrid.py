"""Find the pixels of enlarged pixel art, even when its grid is uneven (SPEC-025).

Images saved from a browser or drawn by an AI rarely have cells of one exact size. The grid lines
are where colors change, so the cuts are chosen by dynamic programming: about one cell apart, each
one on the strongest change nearby.
"""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.domain.sprite import MAX_MEASURED_SIDE
from texture_gen.domain.types import RGBAImage

type Floats = NDArray[np.float64]
type Cuts = NDArray[np.intp]

MIN_CELL = 2.0
"""Smallest cell looked for; cells of one pixel are images at their real size."""
CELL_STEP = 1.03
"""Ratio between the cell sizes tried."""
USUAL_SIDE = 64
"""Pixels on the longest side of most drawings: the sizes tried are spaced from here."""
MIN_CELLS = 5
"""Fewest cells on the longest side of a drawing."""
SLACK = 0.35
"""How much a cell may be larger or smaller than the average one."""
DRIFT = 0.12
"""Most the average cell of a grid may differ from the size it was looked for with."""
STIFFNESS = 4.0
"""Cost of an uneven cell, in average cuts per squared relative deviation."""
ALPHA_EDGE = 0.5
"""Color difference between a visible and a transparent pixel (about black to middle gray)."""


@dataclass(frozen=True, eq=False)
class PixelGrid:
    """Grid lines of a drawing.

    Attributes:
        rows: Position of the horizontal lines, from 0 to the height.
        cols: Position of the vertical lines, from 0 to the width.
        clarity: How much more of the color changes fall on the lines than by chance: about 0
            in a photo, 1 when every change is on a line.
    """

    rows: Cuts
    cols: Cuts
    clarity: float


def _changes(img: RGBAImage) -> tuple[Floats, Floats]:
    """Color change across every horizontal and vertical line of the image (borders are 0)."""
    visible = img[..., 3] >= ALPHA_THRESHOLD
    lab = np.asarray(srgb_to_oklab(img[..., :3]), dtype=np.float64)
    lab[~visible] = 0.0
    profiles = []
    for axis in (0, 1):
        delta = np.sqrt(np.sum(np.diff(lab, axis=axis) ** 2, axis=-1))
        edge = np.diff(visible.astype(np.int8), axis=axis) != 0
        profile = np.where(edge, ALPHA_EDGE, delta).sum(axis=1 - axis)
        profiles.append(np.concatenate([[0.0], profile, [0.0]]))
    return profiles[0], profiles[1]


def exact_scale(img: RGBAImage) -> int:
    """Largest ``k`` for which the image is an exact ``k`` times enlargement (1 if none)."""
    lines = [
        np.flatnonzero(np.any(np.diff(img.astype(np.int16), axis=axis) != 0, axis=(1 - axis, 2)))
        for axis in (0, 1)
    ]
    return math.gcd(*img.shape[:2], *(int(at) + 1 for found in lines for at in found))


def _near(profile: Floats, reach: int) -> Floats:
    """Change within ``reach`` pixels of every line (blurred edges spread over a few)."""
    total = np.concatenate([[0.0], np.cumsum(profile)])
    at = np.arange(len(profile))
    near = total[np.minimum(at + reach + 1, len(profile))] - total[np.maximum(at - reach, 0)]
    return np.asarray(near)


def _cut(gain: Floats, cell: float) -> Cuts:
    """Lines from the first to the last position, about ``cell`` apart, with the most gain."""
    last = len(gain) - 1
    low = max(1, math.floor(cell * (1 - SLACK)))
    high = max(low + 1, math.ceil(cell * (1 + SLACK)))
    steps = np.arange(low, high + 1)
    unit = float(gain.sum()) * cell / max(last, 1) / max(1.0, 2 * _reach(cell) + 1)
    cost = STIFFNESS * unit * (steps / cell - 1) ** 2
    best = np.full(last + 1, -np.inf)
    best[0] = 0.0
    origin = np.zeros(last + 1, dtype=np.intp)
    for start in range(low, last + 1, low):  # a line only depends on lines `low` or more before
        at = np.arange(start, min(start + low, last + 1))
        before = at[:, None] - steps[None]
        value = np.where(before >= 0, best[np.maximum(before, 0)] - cost, -np.inf)
        choice = np.argmax(value, axis=1)
        best[at] = value[np.arange(len(at)), choice] + gain[at]
        origin[at] = before[np.arange(len(at)), choice]
    if not np.isfinite(best[last]):
        return np.rint(np.linspace(0, last, max(1, round(last / cell)) + 1)).astype(np.intp)
    cuts = [last]
    while cuts[-1] > 0:
        cuts.append(int(origin[cuts[-1]]))
    return np.array(cuts[::-1], dtype=np.intp)


def _reach(cell: float) -> int:
    return round(cell * 0.1)


def _grid(
    profiles: tuple[Floats, Floats], raw: tuple[Floats, Floats], cell: float
) -> tuple[PixelGrid, float]:
    """The best grid with cells of about ``cell`` pixels, and its score.

    The score is the average change on a line, times the share of all changes the lines explain,
    squared. Half the right cell doubles the lines for the same changes, so it scores half; a
    larger cell keeps only the strongest changes and explains few of them.
    """
    cuts, on_lines, total, lines = [], 0.0, 0.0, 0
    for profile in profiles:
        gain = _near(profile, _reach(cell))
        cut = _cut(gain, cell)
        cuts.append(cut)
        on_lines += float(gain[cut[1:-1]].sum())
        total += float(profile.sum())
        lines += len(cut) - 2
    grid = PixelGrid(cuts[0], cuts[1], _clarity(raw, cuts))
    if total <= 0 or lines <= 0:
        return grid, 0.0
    return grid, on_lines * (on_lines / total) ** 2 / lines


def _clarity(profiles: tuple[Floats, Floats], cuts: list[Cuts]) -> float:
    on_lines = total = covered = size = 0.0
    for profile, lines in zip(profiles, cuts, strict=True):
        reach = _reach(len(profile) / max(len(lines) - 1, 1))
        on_lines += float(_near(profile, reach)[lines[1:-1]].sum())
        total += float(profile.sum())
        covered += (len(lines) - 2) * (2 * reach + 1)
        size += len(profile)
    chance = covered / size
    if total <= 0 or chance >= 1:
        return 0.0
    return max(0.0, (on_lines / total - chance) / (1 - chance))


def _is_steady(grid: PixelGrid, side: int, cell: float) -> bool:
    """Whether the cells found have the size looked for (else lines were skipped to fit it)."""
    found = side / (max(len(grid.rows), len(grid.cols)) - 1)
    return abs(found / cell - 1) <= DRIFT


def _cell_sizes(side: int) -> list[float]:
    """Cell sizes to try, from few large cells to ``MAX_MEASURED_SIDE`` small ones."""
    smallest, largest = max(MIN_CELL, side / (MAX_MEASURED_SIDE * 1.1)), side / MIN_CELLS
    usual = max(MIN_CELL, side / (USUAL_SIDE * 1.1))
    up = max(1, math.ceil(math.log(max(largest / usual, 1.0)) / math.log(CELL_STEP)))
    down = math.floor(math.log(usual / smallest) / math.log(CELL_STEP))
    return [usual * CELL_STEP**i for i in range(-down, up + 1)]


def find_grid(img: RGBAImage, pixels: int | None = None) -> PixelGrid:
    """Grid lines of one cropped drawing.

    Args:
        img: The drawing, transparent outside, cropped to its visible pixels.
        pixels: Pixels wanted on the longest side; by default they are measured.

    Returns:
        The grid; ``clarity`` tells whether the image really is pixel art.
    """
    profiles = _changes(img)
    # what is left in the middle of the cells (paper texture, JPEG noise) is not a line
    flat = (
        np.maximum(profiles[0] - np.median(profiles[0]), 0.0),
        np.maximum(profiles[1] - np.median(profiles[1]), 0.0),
    )
    side = max(img.shape[:2])
    if pixels is not None:
        grids = [
            _grid(flat, profiles, side / pixels * ratio)[0] for ratio in np.linspace(0.85, 1.15, 13)
        ]
        right = [g for g in grids if max(len(g.rows), len(g.cols)) - 1 == pixels]
        if right:
            return max(right, key=lambda g: g.clarity)
        rows, cols = (
            np.rint(np.linspace(0, n, max(1, round(n * pixels / side)) + 1)).astype(np.intp)
            for n in img.shape[:2]
        )
        return PixelGrid(rows, cols, 1.0)
    tried = [(cell, *_grid(flat, profiles, cell)) for cell in _cell_sizes(side)]
    steady = [result for result in tried if _is_steady(result[1], side, result[0])]
    return max(steady or tried, key=lambda result: result[2])[1]


def sample_cells(img: RGBAImage, grid: PixelGrid) -> RGBAImage:
    """One pixel per cell: the median color of its middle, visible if most of it is."""
    out = np.zeros((len(grid.rows) - 1, len(grid.cols) - 1, 4), dtype=np.uint8)
    for y in range(out.shape[0]):
        for x in range(out.shape[1]):
            cell = img[_middle(grid.rows, y), _middle(grid.cols, x)].reshape(-1, 4)
            visible = cell[cell[:, 3] >= ALPHA_THRESHOLD]
            if 2 * len(visible) > len(cell):
                out[y, x] = (*np.rint(np.median(visible[:, :3], axis=0)).astype(np.uint8), 255)
    return out


def _middle(cuts: Cuts, index: int) -> slice:
    start, stop = int(cuts[index]), int(cuts[index + 1])
    margin = (stop - start - 1) // 4 if stop - start > 2 else 0  # noqa: PLR2004
    return slice(start + margin, max(stop - margin, start + margin + 1))
