"""A small font and pieces to put screens together without the game."""

from pathlib import Path
from typing import Any

import numpy as np

from texture_gen.domain.font import FontSource, LetterSheet
from texture_gen.infra.vanilla import VanillaLibrary

WIDTHS = {"a": 5, "b": 5, "i": 1, "l": 2, "A": 5, "o": 5, "1": 5, ".": 1}
"""Painted columns of each letter; the game adds an empty one."""


def small_font() -> FontSource:
    """Letters that are full rectangles, 7 pixels tall."""
    image = np.zeros((8, 8 * len(WIDTHS), 4), dtype=np.uint8)
    for column, width in enumerate(WIDTHS.values()):
        image[:7, column * 8 : column * 8 + width] = 255
    accent = np.zeros((12, 9, 4), dtype=np.uint8)
    accent[:10, :5] = 255
    sheets = (
        LetterSheet(accent, ("á",), 12, 10),
        LetterSheet(image, ("".join(WIDTHS),), 8, 7),
    )
    return FontSource(sheets, {" ": 4})


class FontLibrary(VanillaLibrary):
    """A game with letters and nothing else."""

    def __init__(self, folder: Path) -> None:
        """Use an empty folder."""
        super().__init__(folder, folder)

    def read_font(self, version: str | None = None) -> FontSource:
        """The small font."""
        return small_font()


def _box(width: int, height: int, tones: str) -> dict[str, Any]:
    k, m = tones
    rows = [k * width, *[k + m * (width - 2) + k] * (height - 2), k * width]
    return {"shape": {"type": "grid", "rows": rows}}


PIECES: dict[str, Any] = {
    "name": "kit",
    "kind": "gui",
    "mode": "compose",
    "compose": {"legend": {"k": "#1e1b22", "m": "#5a5563", "d": "#2c2933", "g": "#e8c25a"}},
    "gui": {
        "pieces": [
            {
                "name": "panel",
                "size": [8, 8],
                "layers": [_box(8, 8, "kd")],
                "stretch": {"type": "nine_slice", "border": 2},
            },
            {
                "name": "node",
                "size": [22, 22],
                "layers": [_box(22, 22, "km")],
                "states": {"bought": [_box(22, 22, "gm")]},
            },
            {
                "name": "bar",
                "size": [40, 6],
                "layers": [_box(40, 6, "kd")],
                "states": {"full": [_box(40, 6, "kg")]},
                "fill": "right",
            },
        ]
    },
}
