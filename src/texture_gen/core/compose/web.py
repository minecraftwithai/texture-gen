"""A skin stretched between ribs: wings, fins, leaves, sails (SPEC-035)."""

import zlib
from itertools import pairwise

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.compose import Web
from texture_gen.domain.sprite import EMPTY_CELL

type Floats = NDArray[np.float64]
type Cells = NDArray[np.str_]
type Mask = NDArray[np.bool_]

_STEPS = 16
"""Straight pieces the edge between two tips is drawn with."""
_TOOTH = 2.0
"""Width in pixels of the teeth of a ragged edge."""
_BITE = 3.5
"""Deepest tooth of a ragged edge, in pixels."""
_HALF = 0.5
_EPS = 1e-6


def _to_polyline(points: Floats, line: Floats) -> Floats:
    """Distance from every point to the closest point of ``line``."""
    best = np.full(points.shape[:-1], np.inf)
    for a, b in pairwise(line):
        side = b - a
        length2 = float(side @ side)
        t = np.clip((points - a) @ side / length2, 0, 1) if length2 else np.zeros(best.shape)
        best = np.minimum(best, np.linalg.norm(points - (a + t[..., None] * side), axis=-1))
    return best


def _inside(points: Floats, outline: Floats) -> Mask:
    """Even-odd test of every point against a closed outline."""
    x, y = points[..., 0], points[..., 1]
    inside = np.zeros(x.shape, dtype=bool)
    for (x1, y1), (x2, y2) in pairwise([*outline, outline[0]]):
        if y1 != y2:
            crosses = (y >= min(y1, y2)) & (y < max(y1, y2))
            inside ^= crosses & (x < x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    return inside


def _edge(first: Floats, second: Floats, web: Web) -> Floats:
    """The outer edge between the tips of two ribs, coming in toward their roots."""
    share = np.linspace(0, 1, _STEPS + 1)[:, None]
    tips = first[-1] + share * (second[-1] - first[-1])
    roots = first[0] + share * (second[0] - first[0])
    deep = web.dip * 4 * share * (1 - share)
    return np.asarray(tips + deep * (roots - tips))


def _bites(web: Web, edge: Floats, points: Floats) -> Floats:
    """Pixels of skin missing at every point, by the closest place of the edge."""
    if web.edge == "smooth":
        return np.zeros(points.shape[:-1])
    lengths = np.linalg.norm(np.diff(edge, axis=0), axis=1)
    along = np.concatenate([[0.0], np.cumsum(lengths)])
    closest = np.argmin(np.linalg.norm(points[..., None, :] - edge, axis=-1), axis=-1)
    tooth = np.floor(along[closest] / _TOOTH + _EPS).astype(np.int64)
    # Same length, same teeth: mirrored ribs give a mirrored edge.
    key = zlib.crc32(f"{along[-1]:.3f}".encode())
    table = np.random.default_rng(key).random(int(tooth.max()) + 1) * _BITE
    return np.asarray(table[np.minimum(tooth, tooth.max() - tooth)])


def _line(points: tuple[tuple[int, int], ...]) -> list[tuple[int, int]]:
    """The pixels of a 1 px line, without corners that touch twice."""
    pixels = [points[0]]
    for (x0, y0), (x1, y1) in pairwise(points):
        steps = max(abs(x1 - x0), abs(y1 - y0))
        for step in range(1, steps + 1):
            # Rounded away from the start, so that a mirrored rib gives mirrored pixels.
            dx, dy = (x1 - x0) * step / steps, (y1 - y0) * step / steps
            pixel = (
                x0 + int(np.sign(dx) * np.floor(abs(dx) + 0.5)),
                y0 + int(np.sign(dy) * np.floor(abs(dy) + 0.5)),
            )
            pixels.append(pixel)
    return pixels


def web_cells(web: Web, height: int, width: int) -> Cells:
    """The characters of a web on a ``height x width`` canvas (``'.'``: nothing).

    Pixels are taken by their index, like those of a line: a rib goes through the middle of the
    pixels it names.
    """
    cells = np.full((height, width), EMPTY_CELL, dtype="<U1")
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64)
    points = np.stack([xs, ys], axis=-1)
    ribs = [np.array(rib, dtype=np.float64) for rib in web.ribs]
    tones = np.array(list(web.tones), dtype="<U1")
    for first, second in pairwise(ribs):
        edge = _edge(first, second, web)
        roots = np.stack([first[0], second[0]])
        outline = np.concatenate([first, edge[1:-1], second[::-1]])
        # Pixels the outline goes through belong to the skin too.
        skin = _inside(points, outline) | (
            _to_polyline(points, np.vstack([outline, outline[:1]])) < _HALF
        )
        from_root, to_edge = _to_polyline(points, roots), _to_polyline(points, edge)
        share = from_root / np.maximum(from_root + to_edge, _EPS)
        skin &= to_edge >= np.floor(_bites(web, edge, points))
        tone = np.clip(np.floor(share * len(tones) + _EPS), 0, len(tones) - 1).astype(np.int64)
        painted = skin & (tones[tone] != EMPTY_CELL)
        cells[painted] = tones[tone][painted]
    if web.rib:
        for rib in web.ribs:
            pixels = _line(rib)
            for index, (x, y) in enumerate(pixels):
                char = web.rib[index * len(web.rib) // len(pixels)]
                if 0 <= x < width and 0 <= y < height and char != EMPTY_CELL:
                    cells[y, x] = char
    return cells
