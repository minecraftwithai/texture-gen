"""Hand-drawn (grid) compose specs for the SPEC-022 tests."""

import copy
from typing import Any

import numpy as np

from texture_gen.domain.types import RGBAImage

GEM_ROWS = [
    "..kkkk..",
    ".klwlbk.",
    "klwlbbdk",
    "kllbbbdk",
    "klbbbddk",
    "kbbbdddk",
    ".kbdddk.",
    "..kkkk..",
]
GEM_LEGEND = {"k": "#4a0f1c", "d": "#8a1c30", "b": "#b3283a", "l": "#e0586a", "w": "#ffc4c4"}

GRID_GEM: dict[str, Any] = {
    "name": "ruby",
    "kind": "item",
    "mode": "compose",
    "compose": {
        "legend": GEM_LEGEND,
        "layers": [{"shape": {"type": "grid", "x": 4, "y": 4, "rows": GEM_ROWS}}],
    },
}

BRICK_ROWS = [
    "mmmmmmmmmmmmmmmm",
    "mlllllldmlllllld",
    "mlbbbbbdmlbbwbbd",
    "mlbbbbbdmlbbbbbd",
    "mddddddkmddddddk",
    "mmmmmmmmmmmmmmmm",
    "llldmlllllldmlll",
    "bbbdmlbbbbbdmlbb",
    "bwbdmlbbbbbdmlbb",
    "dddkmddddddkmddd",
    "mmmmmmmmmmmmmmmm",
    "mlllllldmlllllld",
    "mlbbbbbdmlbbbbbd",
    "mlbwbbbdmlbbbbbd",
    "mlbbbbbdmlbbbbbd",
    "mddddddkmddddddk",
]
BRICK_LEGEND = GEM_LEGEND | {"m": "#3a1a24"}

GRID_BRICKS: dict[str, Any] = {
    "name": "ruby_bricks",
    "kind": "block",
    "mode": "compose",
    "compose": {
        "legend": BRICK_LEGEND,
        "layers": [{"shape": {"type": "grid", "rows": BRICK_ROWS}}],
    },
}


def grid_gem(**changes: Any) -> dict[str, Any]:
    """A copy of :data:`GRID_GEM` with top-level ``changes``."""
    return copy.deepcopy(GRID_GEM) | changes


def grid_bricks(**changes: Any) -> dict[str, Any]:
    """A copy of :data:`GRID_BRICKS` with top-level ``changes``."""
    return copy.deepcopy(GRID_BRICKS) | changes


def drawn(rows: list[str], legend: dict[str, str], size: int, x: int = 0, y: int = 0) -> RGBAImage:
    """What ``rows`` should look like on a ``size × size`` canvas, worked out pixel by pixel."""
    img = np.zeros((size, size, 4), dtype=np.uint8)
    for dy, row in enumerate(rows):
        for dx, char in enumerate(row):
            if char != ".":
                img[y + dy, x + dx] = (*bytes.fromhex(legend[char][1:]), 255)
    return img


GRASS_LEGEND = {"g": "#7a3fb0", "h": "#9a5fd0", "j": "#5c2c8a", "e": "#79553a", "f": "#5e402b"}
GRASS_TOP = ["ghggjggh" * 2, "gjgghggg" * 2] * 8
GRASS_SIDE = ["ghggjggh" * 2, "gjgghggg" * 2, "gejgfgeg" * 2, *["eeefeeee" * 2, "efeeeefe" * 2] * 6,
              "eeeeefee" * 2]  # fmt: skip
GRASS_BOTTOM = ["eeefeeee" * 2, "efeeeefe" * 2] * 8


def _grid_layer(rows: list[str]) -> list[dict[str, Any]]:
    return [{"shape": {"type": "grid", "rows": rows}}]


def grass_block(**changes: Any) -> dict[str, Any]:
    """A purple grass block with a different drawing on top, sides and bottom."""
    return {
        "name": "purple_grass",
        "kind": "block",
        "mode": "compose",
        "compose": {
            "legend": GRASS_LEGEND,
            "faces": {
                "top": _grid_layer(GRASS_TOP),
                "side": _grid_layer(GRASS_SIDE),
                "bottom": _grid_layer(GRASS_BOTTOM),
            },
        },
    } | changes
