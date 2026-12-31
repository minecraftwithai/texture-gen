"""Embedded 3×5 bitmap font, so previews never depend on system fonts."""

import numpy as np

from texture_gen.core.preview.canvas import LABEL_COLOR, RGB, check_positive
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import GenerationError

GLYPH_WIDTH = 3
GLYPH_HEIGHT = 5
SPACING = 1
"""Blank columns between two glyphs (before scaling)."""

GLYPHS: dict[str, tuple[str, ...]] = {
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("###", "..#", "###", "#..", "###"),
    "3": ("###", "..#", ".##", "..#", "###"),
    "4": ("#.#", "#.#", "###", "..#", "..#"),
    "5": ("###", "#..", "###", "..#", "###"),
    "6": ("###", "#..", "###", "#.#", "###"),
    "7": ("###", "..#", "..#", ".#.", ".#."),
    "8": ("###", "#.#", "###", "#.#", "###"),
    "9": ("###", "#.#", "###", "..#", "###"),
    "A": (".#.", "#.#", "###", "#.#", "#.#"),
    "B": ("##.", "#.#", "##.", "#.#", "##."),
    "C": (".##", "#..", "#..", "#..", ".##"),
    "D": ("##.", "#.#", "#.#", "#.#", "##."),
    "E": ("###", "#..", "##.", "#..", "###"),
    "F": ("###", "#..", "##.", "#..", "#.."),
    "G": (".##", "#..", "#.#", "#.#", ".##"),
    "H": ("#.#", "#.#", "###", "#.#", "#.#"),
    "I": ("###", ".#.", ".#.", ".#.", "###"),
    "J": ("..#", "..#", "..#", "#.#", ".#."),
    "K": ("#.#", "#.#", "##.", "#.#", "#.#"),
    "L": ("#..", "#..", "#..", "#..", "###"),
    "M": ("#.#", "###", "###", "#.#", "#.#"),
    "N": ("##.", "#.#", "#.#", "#.#", "#.#"),
    "O": (".#.", "#.#", "#.#", "#.#", ".#."),
    "P": ("##.", "#.#", "##.", "#..", "#.."),
    "Q": (".#.", "#.#", "#.#", "##.", ".##"),
    "R": ("##.", "#.#", "##.", "#.#", "#.#"),
    "S": (".##", "#..", ".#.", "..#", "##."),
    "T": ("###", ".#.", ".#.", ".#.", ".#."),
    "U": ("#.#", "#.#", "#.#", "#.#", "###"),
    "V": ("#.#", "#.#", "#.#", "#.#", ".#."),
    "W": ("#.#", "#.#", "###", "###", "#.#"),
    "X": ("#.#", "#.#", ".#.", "#.#", "#.#"),
    "Y": ("#.#", "#.#", ".#.", ".#.", ".#."),
    "Z": ("###", "..#", ".#.", "#..", "###"),
    " ": ("...", "...", "...", "...", "..."),
    "#": ("#.#", "###", "#.#", "###", "#.#"),
    "×": ("...", "#.#", ".#.", "#.#", "..."),
    "+": ("...", ".#.", "###", ".#.", "..."),
    "-": ("...", "...", "###", "...", "..."),
    "_": ("...", "...", "...", "...", "###"),
    "(": (".#.", "#..", "#..", "#..", ".#."),
    ")": (".#.", "..#", "..#", "..#", ".#."),
    ".": ("...", "...", "...", "...", ".#."),
    ":": ("...", ".#.", "...", ".#.", "..."),
    "/": ("..#", "..#", ".#.", "#..", "#.."),
    "%": ("#.#", "..#", ".#.", "#..", "#.#"),
    "=": ("...", "###", "...", "###", "..."),
    ",": ("...", "...", "...", ".#.", "#.."),
}

_MASKS = {c: np.array([[p == "#" for p in row] for row in rows]) for c, rows in GLYPHS.items()}


def text_size(text: str, scale: int = 1) -> tuple[int, int]:
    """``(height, width)`` in pixels of ``text`` rendered at ``scale``."""
    width = len(text) * (GLYPH_WIDTH + SPACING) - SPACING if text else 0
    return GLYPH_HEIGHT * scale, width * scale


def render_text(text: str, scale: int = 1, color: RGB = LABEL_COLOR) -> RGBAImage:
    """Render one line of text with the embedded font.

    Args:
        text: The text; lowercase letters are drawn as uppercase.
        scale: Integer zoom of each font pixel.
        color: Text color.

    Returns:
        An RGBA image: ``color`` where there is ink (alpha 255), transparent elsewhere.

    Raises:
        GenerationError: If ``scale < 1`` or a character is not in the font.
    """
    check_positive(scale, "scale")
    text = text.upper()
    unknown = sorted({c for c in text if c not in _MASKS})
    if unknown:
        msg = f"characters {', '.join(map(repr, unknown))} are not in the preview font"
        raise GenerationError(msg)
    height, width = text_size(text)
    mask = np.zeros((height, width), dtype=bool)
    for i, char in enumerate(text):
        x = i * (GLYPH_WIDTH + SPACING)
        mask[:, x : x + GLYPH_WIDTH] = _MASKS[char]
    mask = np.repeat(np.repeat(mask, scale, axis=0), scale, axis=1)
    out = np.zeros((*mask.shape, 4), dtype=np.uint8)
    out[mask] = (*color, 255)
    return out
