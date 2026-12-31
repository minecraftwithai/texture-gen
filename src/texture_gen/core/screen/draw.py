"""Draw a screen as the game would show it (SPEC-042)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from texture_gen.core.gui import filled, stretched
from texture_gen.core.preview.canvas import SLOT_BG, SLOT_DARK, SLOT_LIGHT, canvas, over
from texture_gen.core.screen.font import GameFont, shadow_of
from texture_gen.core.screen.layout import Placed, Rect
from texture_gen.domain.gui import FULL, GuiPiece
from texture_gen.domain.screen import SLOT, WHITE, Element, ScreenSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

ICON = 16
"""Side of an item on the screen."""
_LINE_COLOR = (190, 190, 190)
_FLAT = {"dark": (28, 28, 32), "light": (198, 198, 198)}
_SKY, _GROUND = ((120, 167, 255), (190, 214, 255)), ((104, 138, 66), (78, 104, 50))
_HORIZON = 0.6
_DIM = 0.28
"""Light left in the world behind a menu."""


@dataclass(frozen=True, eq=False)
class Art:
    """What the elements show.

    Attributes:
        pieces: By ``'<sheet>/<piece>'``: the piece and its looks.
        icons: By the name of their texture.
        font: The game's letters; ``None`` when no element has text.
    """

    pieces: dict[str, tuple[GuiPiece, dict[str, RGBAImage]]] = field(default_factory=dict)
    icons: dict[str, RGBAImage] = field(default_factory=dict)
    font: GameFont | None = None

    def letters(self) -> GameFont:
        """The font."""
        assert self.font is not None
        return self.font

    def measure(self, element: Element) -> tuple[int, int] | None:
        """The size of an element; ``None`` for a group without one.

        Raises:
            SpecError: A piece that does not stretch, in another size.
        """
        match element.type:
            case "text":
                font = self.letters()
                own = font.size(font.lines(element.text or "", element.wrap))
            case "icon":
                height, width = self.icons[element.texture or ""].shape[:2]
                shrink = max(width, height, ICON) / ICON
                own = max(round(width / shrink), 1), max(round(height / shrink), 1)
            case "slots":
                columns, rows = element.grid or (1, 1)
                return columns * SLOT, rows * SLOT
            case "piece" | "bar":
                return self._piece_size(element)
            case _:
                return element.size
        return element.size or own

    def _piece_size(self, element: Element) -> tuple[int, int]:
        piece = self.pieces[element.piece or ""][0]
        if element.size is None or element.size == piece.size:
            return piece.size
        if piece.stretch is None:
            msg = (
                f"element {element.id!r}: {element.piece!r} is {piece.size[0]}x{piece.size[1]} and "
                "does not stretch: leave 'size' out, or give the piece a 'stretch'"
            )
            raise SpecError(msg)
        left, top, right, bottom = piece.stretch.borders
        if element.size[0] < left + right or element.size[1] < top + bottom:
            msg = (
                f"element {element.id!r}: size {list(element.size)} is smaller than the corners of "
                f"{element.piece!r} together: at least [{left + right}, {top + bottom}]"
            )
            raise SpecError(msg)
        return element.size

    def look(self, element: Element, size: tuple[int, int]) -> RGBAImage:
        """The piece of an element, at its size; a bar as full as it says."""
        piece, looks = self.pieces[element.piece or ""]

        def sized(name: str) -> RGBAImage:
            img = looks[name]
            grows = piece.stretch is not None and size != piece.size
            return stretched(img, piece.stretch, size) if grows and piece.stretch else img

        if element.type == "bar" and piece.fill is not None:
            value = 1.0 if element.value is None else element.value
            return filled(sized(element.state), sized(FULL), piece.fill, value)
        return sized(element.state)


def backdrop(screen: ScreenSpec, size: tuple[int, int]) -> RGBAImage:
    """What is behind the screen."""
    width, height = size
    if screen.background in _FLAT:
        return canvas(height, width, _FLAT[screen.background])
    horizon = round(height * _HORIZON)
    out = canvas(height, width)
    parts = ((slice(0, horizon), _SKY), (slice(horizon, height), _GROUND))
    for rows, (first, last) in parts:
        count = rows.stop - rows.start
        share = np.linspace(0, 1, count)[:, None, None]
        out[rows, :, :3] = np.rint(np.array(first) * (1 - share) + np.array(last) * share)
    if screen.background == "dim":
        out[..., :3] = np.rint(out[..., :3] * _DIM)
    return out


def _put(img: RGBAImage, drawing: RGBAImage, at: tuple[int, int]) -> None:
    """Paint a drawing over an opaque image: what fits in it."""
    x, y = at
    height, width = img.shape[:2]
    top, left = max(y, 0), max(x, 0)
    seen = drawing[top - y : max(height - y, 0), left - x : max(width - x, 0)]
    if seen.size:
        region = img[top : top + seen.shape[0], left : left + seen.shape[1]]
        region[..., :3] = over(seen, region[..., :3])


def _plain_slot() -> RGBAImage:
    out = canvas(SLOT, SLOT, SLOT_BG)
    out[0, :, :3] = out[:, 0, :3] = SLOT_DARK
    out[-1, :, :3] = out[:, -1, :3] = SLOT_LIGHT
    return out


def _slots(img: RGBAImage, placed: Placed, art: Art) -> None:
    element, rect = placed.element, placed.rect
    slot = _plain_slot()
    if element.piece is not None:
        slot = art.look(element, art.pieces[element.piece][0].size)
    for y in range(rect.y, rect.bottom, SLOT):
        for x in range(rect.x, rect.right, SLOT):
            _put(img, slot, (x, y))


def _line(img: RGBAImage, placed: Placed) -> None:
    color = _LINE_COLOR if placed.element.color is None else placed.element.color.rgba[:3]
    mark = canvas(placed.element.thickness, placed.element.thickness, color)
    before = placed.element.thickness // 2
    for x, y in line_points(placed.path):
        _put(img, mark, (x - before, y - before))


def line_points(path: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Every pixel along the corners of a line."""
    out = []
    for (x1, y1), (x2, y2) in pairwise(path):
        steps = max(abs(x2 - x1), abs(y2 - y1), 1)
        out += [
            (round(x1 + (x2 - x1) * step / steps), round(y1 + (y2 - y1) * step / steps))
            for step in range(steps + 1)
        ]
    return out


def _icon(img: RGBAImage, placed: Placed, art: Art) -> None:
    rect, icon = placed.rect, art.icons[placed.element.texture or ""]
    rows = np.arange(rect.height) * icon.shape[0] // rect.height
    columns = np.arange(rect.width) * icon.shape[1] // rect.width
    _put(img, icon[np.ix_(rows, columns)], (rect.x, rect.y))


def _text(img: RGBAImage, placed: Placed, art: Art) -> None:
    element, rect, font = placed.element, placed.rect, art.letters()
    lines = font.lines(element.text or "", element.wrap)
    red, green, blue, _ = (element.color or WHITE).rgba
    if element.shadow:
        font.write(img, lines, (rect.x + 1, rect.y + 1), shadow_of((red, green, blue)))
    font.write(img, lines, (rect.x, rect.y), (red, green, blue))


type Watch = Callable[[Placed, RGBAImage], None]
"""Sees each element right before it is drawn, with what is behind it."""


def draw(img: RGBAImage, placed: Sequence[Placed], art: Art, watch: Watch | None = None) -> None:
    """Draw the elements on an opaque image, in order."""
    for one in placed:
        if watch is not None:
            watch(one, img)
        match one.element.type:
            case "piece" | "bar":
                size = one.rect.width, one.rect.height
                _put(img, art.look(one.element, size), (one.rect.x, one.rect.y))
            case "slots":
                _slots(img, one, art)
            case "line":
                _line(img, one)
            case "icon":
                _icon(img, one, art)
            case "text":
                _text(img, one, art)
            case "group":
                pass


def view(content: RGBAImage, rect: Rect, behind: RGBAImage) -> RGBAImage:
    """The part of the content inside the window, over what is behind where it ends."""
    out = behind.copy()
    _put(out, content, (-rect.x, -rect.y))
    return out
