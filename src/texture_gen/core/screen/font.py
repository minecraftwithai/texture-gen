"""Write with the letters of the user's game, as wide as the game writes them (SPEC-042)."""

from dataclasses import dataclass, field

import numpy as np

from texture_gen.domain.font import FontSource, LetterSheet
from texture_gen.domain.types import RGBAImage

LINE = 9
"""Pixels from one line of text to the next."""
_BASE = 7
"""Pixels from the top of a line to the line letters stand on."""
_UNKNOWN = 6
"""Width of a letter these sheets do not have."""
_SHADE = 4
"""The shadow is this many times darker."""


@dataclass(frozen=True, eq=False)
class Letter:
    """A letter ready to draw.

    Attributes:
        mask: Where it paints, from 0 to 1.
        advance: Pixels to the next letter.
        top: Row of its first line of pixels; negative over the line of text.
    """

    mask: np.ndarray
    advance: int
    top: int


def _cell(sheet: LetterSheet, row: int, column: int) -> Letter:
    height = sheet.image.shape[0] // len(sheet.chars)
    width = sheet.image.shape[1] // len(sheet.chars[0])
    alpha = sheet.image[row * height : (row + 1) * height, column * width :][:, :width, 3] / 255.0
    scale = sheet.height / height
    painted = np.flatnonzero(alpha.any(axis=0))
    own = int(painted[-1]) + 1 if len(painted) else 0
    if scale != 1:
        rows = (np.arange(sheet.height) / scale).astype(int)
        columns = (np.arange(max(round(own * scale), 1)) / scale).astype(int)
        alpha = alpha[np.ix_(rows, columns)]
    return Letter(alpha, int(0.5 + own * scale) + 1, _BASE - sheet.ascent)


@dataclass(eq=False)
class GameFont:
    """The game's font; letters are cut from their sheet the first time they are used."""

    source: FontSource
    _letters: dict[str, Letter] = field(default_factory=dict)
    _places: dict[str, tuple[LetterSheet, int, int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Note where each letter is; the first sheet that has it wins."""
        for sheet in self.source.sheets:
            for row, chars in enumerate(sheet.chars):
                for column, char in enumerate(chars):
                    if char != "\0":
                        self._places.setdefault(char, (sheet, row, column))

    def knows(self, char: str) -> bool:
        """Whether the letter can be drawn."""
        return char in self.source.spaces or char in self._places

    def letter(self, char: str) -> Letter:
        """A letter; an empty box for one the sheets do not have."""
        if char not in self._letters:
            self._letters[char] = self._made(char)
        return self._letters[char]

    def _made(self, char: str) -> Letter:
        if char in self.source.spaces:
            return Letter(np.zeros((1, 0)), int(self.source.spaces[char]), 0)
        if char in self._places:
            return _cell(*self._places[char])
        box = np.ones((8, _UNKNOWN - 1))
        box[1:-1, 1:-1] = 0
        return Letter(box, _UNKNOWN, 0)

    def width(self, text: str) -> int:
        """Width of one line, with the empty column after its last letter, as the game counts."""
        return sum(self.letter(char).advance for char in text)

    def lines(self, text: str, wrap: int | None = None) -> list[str]:
        """The text in lines, broken between words to be at most ``wrap`` wide."""
        out = []
        for line in text.split("\n"):
            if wrap is None:
                out.append(line)
                continue
            current = ""
            for word in line.split(" "):
                longer = f"{current} {word}" if current else word
                if current and self.width(longer) > wrap:
                    out.append(current)
                    longer = word
                current = longer
            out.append(current)
        return out

    def size(self, lines: list[str]) -> tuple[int, int]:
        """``(width, height)`` of some lines."""
        return max(1, *(self.width(line) for line in lines)), LINE * len(lines) - 1

    def write(
        self, img: RGBAImage, lines: list[str], at: tuple[int, int], color: tuple[int, int, int]
    ) -> None:
        """Write on an opaque image, what fits in it."""
        for index, line in enumerate(lines):
            x, y = at[0], at[1] + index * LINE
            for char in line:
                letter = self.letter(char)
                _stamp(img, letter.mask, (x, y + letter.top), color)
                x += letter.advance


def shadow_of(color: tuple[int, int, int]) -> tuple[int, int, int]:
    """The color of a text's shadow."""
    red, green, blue = color
    return red // _SHADE, green // _SHADE, blue // _SHADE


def _stamp(
    img: RGBAImage, mask: np.ndarray, at: tuple[int, int], color: tuple[int, int, int]
) -> None:
    x, y = at
    height, width = img.shape[:2]
    top, left = max(y, 0), max(x, 0)
    seen = mask[top - y : max(height - y, 0), left - x : max(width - x, 0)]
    if not seen.size:
        return
    region = img[top : top + seen.shape[0], left : left + seen.shape[1], :3]
    share = seen[..., None]
    region[...] = np.rint(region * (1 - share) + np.array(color) * share).astype(np.uint8)
