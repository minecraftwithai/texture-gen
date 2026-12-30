"""Pieces of a screen: panels, buttons, bars, icons, all on one sheet (SPEC-041).

Everything here is in texture pixels, which are the pixels of the game's interface.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

from pydantic import Field, field_validator, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.compose import LayerSpec

FORMAT = 1
"""Version of the ``gui_sheets`` files. It goes up when their meaning changes."""
NORMAL = "normal"
"""The state every piece has."""
FULL = "full"
"""The state of a bar that is full."""
OLD_SHEET = 256
"""Side of the sheets the interface code of Minecraft 1.20.1 expects."""
MAX_SHEET = 4096
GAP = 1
"""Empty pixels between two drawings of the sheet."""

Side = Annotated[int, Field(ge=1, le=1024)]
PieceSize = tuple[Side, Side]
Border = Annotated[int, Field(ge=0)]
Borders = tuple[Border, Border, Border, Border]
Name = Annotated[str, Field(pattern=SNAKE_CASE)]
Layers = tuple[LayerSpec, ...]
Direction = Literal["right", "left", "up", "down"]
type Corner = tuple[int, int]


class Stretch(DomainModel):
    """How a piece becomes larger."""

    type: Literal["nine_slice", "tile", "stretch"] = Field(
        description=(
            "'nine_slice': the corners stay, the edges and the middle repeat (panels, buttons); "
            "'tile': all of it repeats (backgrounds); 'stretch': its pixels grow."
        )
    )
    border: Border | Borders = Field(
        default=0,
        description=(
            "With 'nine_slice': pixels that never change on each side, one number or [left, top, "
            "right, bottom]."
        ),
    )

    @property
    def borders(self) -> Borders:
        """``(left, top, right, bottom)``."""
        own = self.border
        return own if isinstance(own, tuple) else (own, own, own, own)


class GuiPiece(DomainModel):
    """One piece: its drawing, its states and how it stretches."""

    name: Name = Field(description="snake_case, e.g. 'node', 'mana_bar'.")
    size: PieceSize = Field(description="[width, height] of its drawing, in pixels.")
    layers: Layers = Field(
        min_length=1, description="Its drawing, from its own top-left corner (0, 0)."
    )
    states: dict[Name, Layers] = Field(
        default_factory=dict,
        description=(
            "Other looks, drawn over the normal one: {'hover': [...], 'locked': [...]}. A bar has "
            "'full'."
        ),
    )
    replace: tuple[str, ...] = Field(
        default=(), description="States drawn from nothing, not over the normal look."
    )
    stretch: Stretch | None = Field(
        default=None, description="For pieces used larger than their drawing. Null: never."
    )
    fill: Direction | None = Field(
        default=None,
        description=(
            "For a bar: where it grows to. The normal look is the empty bar and the state 'full' "
            "the full one."
        ),
    )
    show_at: tuple[PieceSize, ...] = Field(
        default=(),
        description="Sizes [width, height] to see in the preview, as it will be on the screen.",
    )

    @model_validator(mode="after")
    def _makes_sense(self) -> Self:
        for problem in (self._state_problem(), self._stretch_problem()):
            if problem:
                msg = f"piece {self.name!r}: {problem}"
                raise ValueError(msg)
        return self

    def _state_problem(self) -> str | None:
        if NORMAL in self.states:
            return "the normal look is 'layers', not a state"
        empty = [state for state, layers in self.states.items() if not layers]
        if empty:
            return f"state {empty[0]!r} has no layers"
        unknown = [state for state in self.replace if state not in self.states]
        if unknown:
            known = ", ".join(self.states) or "none"
            return f"'replace' names {unknown[0]!r}, which is not one of its states ({known})"
        if self.fill is not None and FULL not in self.states:
            return "'fill' needs the state 'full', the drawing of the bar when it is full"
        return None

    def _stretch_problem(self) -> str | None:
        stretch = self.stretch
        if stretch is None:
            return "'show_at' needs 'stretch', which says how it grows" if self.show_at else None
        left, top, right, bottom = stretch.borders
        if stretch.type != "nine_slice":
            return "'border' is only for 'nine_slice'" if any(stretch.borders) else None
        width, height = self.size
        if left + right >= width or top + bottom >= height:
            return (
                f"the borders {list(stretch.borders)} leave no middle in {width}x{height}: make "
                "them smaller than half of the piece"
            )
        small = [size for size in self.show_at if size[0] < left + right or size[1] < top + bottom]
        if small:
            return (
                f"show_at {list(small[0])} is smaller than its corners together: at least "
                f"[{left + right}, {top + bottom}]"
            )
        return None

    @property
    def looks(self) -> tuple[str, ...]:
        """Its states, the normal one first."""
        return (NORMAL, *self.states)


class GuiSpec(DomainModel):
    """The pieces of a screen, all in the same style."""

    pieces: tuple[GuiPiece, ...] = Field(
        min_length=1,
        description=(
            "The pieces, in the order of the sheet. Add new ones at the end: the others keep "
            "their places while the sheet does not grow."
        ),
    )
    sheet: PieceSize | None = Field(
        default=None,
        description="[width, height] of the sheet. Null: the smallest power of 2 that holds all.",
    )

    @field_validator("pieces")
    @classmethod
    def _one_of_each(cls, pieces: tuple[GuiPiece, ...]) -> tuple[GuiPiece, ...]:
        names = Counter(look_name(piece.name, look) for piece in pieces for look in piece.looks)
        twice = [name for name, count in names.items() if count > 1]
        if twice:
            msg = f"two drawings are called {twice[0]!r}: rename a piece or a state"
            raise ValueError(msg)
        return pieces

    @model_validator(mode="after")
    def _fits(self) -> Self:
        place(self)
        return self

    def drawings(self) -> Iterator[tuple[GuiPiece, str]]:
        """Every piece in each of its looks, in the order of the sheet."""
        return ((piece, look) for piece in self.pieces for look in piece.looks)


def look_name(piece: str, look: str) -> str:
    """``node`` for its normal look, ``node_hover`` for another."""
    return piece if look == NORMAL else f"{piece}_{look}"


@dataclass(frozen=True)
class Sheet:
    """Where everything is.

    Attributes:
        size: ``(width, height)``.
        places: The top-left corner ``(x, y)`` of each look of each piece.
    """

    size: tuple[int, int]
    places: dict[str, dict[str, Corner]]


def _in_rows(gui: GuiSpec, size: tuple[int, int]) -> dict[str, dict[str, Corner]] | None:
    """The drawings in rows, in order; ``None`` when they do not fit."""
    places: dict[str, dict[str, Corner]] = {piece.name: {} for piece in gui.pieces}
    x = y = tallest = 0
    for piece, look in gui.drawings():
        width, height = piece.size
        if x > 0 and x + width > size[0]:
            x, y, tallest = 0, y + tallest + GAP, 0
        if width > size[0] or y + height > size[1]:
            return None
        places[piece.name][look] = (x, y)
        x, tallest = x + width + GAP, max(tallest, height)
    return places


def _sizes() -> Iterator[tuple[int, int]]:
    """Powers of 2, small to large: 64x64, 128x64, 128x128."""
    side = 16
    while side <= MAX_SHEET:
        yield side, side
        yield 2 * side, side
        side *= 2


def place(gui: GuiSpec) -> Sheet:
    """Give each drawing its place on the sheet.

    Raises:
        ValueError: They do not fit in the size asked for.
    """
    for size in [gui.sheet] if gui.sheet is not None else _sizes():
        places = _in_rows(gui, size)
        if places is not None:
            return Sheet(size, places)
    if gui.sheet is None:
        msg = f"the pieces do not fit in {MAX_SHEET}x{MAX_SHEET}: use several sheets"
    else:
        needed = place(gui.model_copy(update={"sheet": None})).size
        msg = (
            f"the pieces do not fit in a sheet of {gui.sheet[0]}x{gui.sheet[1]}: use "
            f"{needed[0]}x{needed[1]}, or leave 'sheet' out"
        )
    raise ValueError(msg)


def sheet_data(gui: GuiSpec) -> dict[str, Any]:
    """The places, sizes and borders, for the code of the screen (``<name>.gui.json``)."""
    sheet = place(gui)
    pieces = {}
    for piece in gui.pieces:
        own: dict[str, Any] = {
            "size": list(piece.size),
            "at": {look: list(corner) for look, corner in sheet.places[piece.name].items()},
        }
        if piece.stretch is not None:
            own["stretch"] = {"type": piece.stretch.type, "border": list(piece.stretch.borders)}
        if piece.fill is not None:
            own["fill"] = piece.fill
        pieces[piece.name] = own
    return {"format": FORMAT, "sheet": list(sheet.size), "pieces": pieces}
