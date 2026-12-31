"""Work out where every element of a screen is (SPEC-042)."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from texture_gen.domain.screen import Anchor, Element, ScreenSpec
from texture_gen.errors import SpecError

type Measure = Callable[[Element], tuple[int, int] | None]
"""The size of an element from its drawing or text; ``None`` for a group."""


@dataclass(frozen=True)
class Rect:
    """``x`` and ``y`` of the top-left corner, and the size."""

    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        """First column after it."""
        return self.x + self.width

    @property
    def bottom(self) -> int:
        """First row after it."""
        return self.y + self.height

    def meets(self, other: Rect) -> bool:
        """Whether they share a pixel."""
        across = self.x < other.right and other.x < self.right
        return across and self.y < other.bottom and other.y < self.bottom

    def holds(self, other: Rect) -> bool:
        """Whether the other is all inside."""
        across = self.x <= other.x and other.right <= self.right
        return across and self.y <= other.y and other.bottom <= self.bottom


@dataclass(frozen=True)
class Placed:
    """An element and its place on the screen.

    Attributes:
        element: What it is.
        rect: Where it is, in pixels of the canvas (of the window, when ``fixed``).
        parents: The ids of what it is inside of, from the outermost.
        fixed: It does not scroll.
        path: A line's corners.
    """

    element: Element
    rect: Rect
    parents: tuple[str, ...] = ()
    fixed: bool = False
    path: tuple[tuple[int, int], ...] = field(default=())


def _shares(anchor: Anchor) -> tuple[int, int]:
    """Half-widths and half-heights from the top-left corner: 0, 1 or 2."""
    across = 0 if anchor.endswith("left") else 2 if anchor.endswith("right") else 1
    down = 0 if anchor.startswith("top") else 2 if anchor.startswith("bottom") else 1
    return across, down


def anchored(parent: Rect, size: tuple[int, int], anchor: Anchor, at: tuple[int, int]) -> Rect:
    """An element of that size, its anchor point at ``at`` from the same point of the parent."""
    across, down = _shares(anchor)
    x = parent.x + (parent.width - size[0]) * across // 2 + at[0]
    y = parent.y + (parent.height - size[1]) * down // 2 + at[1]
    return Rect(x, y, *size)


def _size(element: Element, measure: Measure) -> tuple[int, int]:
    if element.type == "line":
        return 0, 0
    own = measure(element)
    if own is not None:
        return own
    ends = []
    for child in element.children:
        if child.type == "line":
            continue
        if child.anchor != "top_left":
            msg = (
                f"group {element.id!r} needs a 'size': {child.id!r} is anchored to its "
                f"{child.anchor}"
            )
            raise SpecError(msg)
        width, height = _size(child, measure)
        ends.append((child.at[0] + width, child.at[1] + height))
    return max((x for x, _ in ends), default=0), max((y for _, y in ends), default=0)


def _place(
    element: Element, parent: Rect, parents: tuple[str, ...], fixed: bool, measure: Measure
) -> Iterator[Placed]:
    rect = anchored(parent, _size(element, measure), element.anchor, element.at)
    yield Placed(element, rect, parents, fixed)
    for child in element.children:
        yield from _place(child, rect, (*parents, element.id), fixed, measure)


def lay_out(
    screen: ScreenSpec, measure: Measure, window: tuple[int, int] | None = None
) -> list[Placed]:
    """Every element in its place, in drawing order; lines go behind what they join.

    Args:
        screen: The screen.
        measure: Sizes of the elements.
        window: Another window to try it in.

    Raises:
        SpecError: A group needs a size, or a line joins what scrolls to what does not.
    """
    seen = Rect(0, 0, *(window or screen.window))
    content = seen if screen.canvas is None else Rect(0, 0, *screen.canvas)
    placed = [
        one
        for element in screen.elements
        for one in _place(element, seen if element.fixed else content, (), element.fixed, measure)
    ]
    by_id = {one.element.id: one for one in placed}
    out = [one for one in placed if one.element.link is None]
    for line in (one for one in placed if one.element.link is not None):
        out = _with_line(out, line, by_id)
    return out


def _with_line(placed: list[Placed], line: Placed, by_id: dict[str, Placed]) -> list[Placed]:
    element = line.element
    assert element.link is not None
    first, last = (by_id[end] for end in element.link)
    if first.fixed != last.fixed:
        msg = f"line {element.id!r} joins an element that scrolls to one that is 'fixed'"
        raise SpecError(msg)
    path = route(first.rect, last.rect, element.route)
    xs, ys = [x for x, _ in path], [y for _, y in path]
    before = element.thickness // 2
    rect = Rect(
        min(xs) - before,
        min(ys) - before,
        max(xs) - min(xs) + element.thickness,
        max(ys) - min(ys) + element.thickness,
    )
    at = min(index for index, one in enumerate(placed) if one.element.id in element.link)
    own = Placed(element, rect, line.parents, first.fixed, path)
    return [*placed[:at], own, *placed[at:]]


def route(first: Rect, last: Rect, how: str) -> tuple[tuple[int, int], ...]:
    """The corners of a line between the middles of the two closest sides."""
    x1, x2 = first.x + first.width // 2, last.x + last.width // 2
    y1, y2 = first.y + first.height // 2, last.y + last.height // 2
    across = max(last.x - first.right, first.x - last.right)
    down = max(last.y - first.bottom, first.y - last.bottom)
    if max(across, down) < 0:
        return (x1, y1), (x2, y2)  # one over the other: nothing to go around
    if down >= across:
        ends = (first.bottom, last.y) if last.y >= first.bottom else (first.y, last.bottom)
        middle = (ends[0] + ends[1]) // 2
        corners = ((x1, middle), (x2, middle))
        start, end = (x1, ends[0]), (x2, ends[1])
    else:
        ends = (first.right, last.x) if last.x >= first.right else (first.x, last.right)
        middle = (ends[0] + ends[1]) // 2
        corners = ((middle, y1), (middle, y2))
        start, end = (ends[0], y1), (ends[1], y2)
    if how == "straight" or start[0] == end[0] or start[1] == end[1]:
        return start, end
    return start, *corners, end
