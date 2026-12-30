"""The letters of the user's own game, to write in the previews (SPEC-042)."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from texture_gen.domain.types import RGBAImage


@dataclass(frozen=True, eq=False)
class LetterSheet:
    """An image with letters in a grid.

    Attributes:
        image: The letters.
        chars: One string per row of the grid.
        height: Height of a letter on the screen, in pixels.
        ascent: Pixels of it above the line it stands on.
    """

    image: RGBAImage
    chars: tuple[str, ...]
    height: int
    ascent: int


@dataclass(frozen=True, eq=False)
class FontSource:
    """A font of the game: the first sheet that has a letter draws it.

    Attributes:
        sheets: In the order the game looks at them.
        spaces: Width of the characters without a drawing.
    """

    sheets: tuple[LetterSheet, ...]
    spaces: Mapping[str, float] = field(default_factory=dict)
