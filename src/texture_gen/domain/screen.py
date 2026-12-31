"""A whole screen put together from its pieces, texts and icons (SPEC-042).

Everything is in pixels of the game's interface. It says where things are, never what they do.
"""

from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import Field, field_validator, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE, Color
from texture_gen.domain.gui import NORMAL
from texture_gen.domain.report import Issue

FORMAT = 1
"""Version of the ``gui_screens`` files. It goes up when their meaning changes."""
SMALLEST = (320, 240)
"""The smallest interface the game draws, whatever the size of its window."""
SLOT = 18
"""Side of a slot, with its border."""
WHITE = Color("#ffffff")

Anchor = Literal[
    "top_left", "top", "top_right", "left", "center", "right", "bottom_left", "bottom",
    "bottom_right",
]  # fmt: skip
ElementType = Literal["piece", "text", "icon", "line", "bar", "slots", "group"]
Offset = tuple[int, int]
Side = Annotated[int, Field(ge=1, le=4096)]
Size = tuple[Side, Side]
Name = Annotated[str, Field(pattern=SNAKE_CASE)]

_NEEDED: dict[ElementType, str | None] = {
    "piece": "piece",
    "text": "text",
    "icon": "texture",
    "line": "link",
    "bar": "piece",
    "slots": "grid",
    "group": None,
}
"""The field each type cannot do without."""


class Element(DomainModel):
    """One thing on the screen. What is inside it goes in ``children`` and moves with it."""

    id: Name = Field(description="Its own name, snake_case: 'mana_bar', 'node_fire'.")
    type: ElementType = Field(
        description=(
            "'piece' (of a kind='gui' sheet), 'text', 'icon', 'line' (between two elements), "
            "'bar', 'slots' (grid of item slots) or 'group' (holds others, draws nothing)."
        )
    )
    at: Offset = Field(
        default=(0, 0), description="[x, y] from the anchor point of the parent, or the window."
    )
    anchor: Anchor = Field(
        default="top_left",
        description=(
            "Which point of the parent 'at' starts from; the same point of the element goes "
            "there. 'center' with [0, 0]: right in the middle."
        ),
    )
    size: Size | None = Field(
        default=None,
        description=(
            "[width, height]. Null: the one of its drawing or text. A piece needs 'stretch' to "
            "have another. A group: enough for its children."
        ),
    )
    piece: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*$",
        description="'<gui texture>/<piece>', e.g. 'magi_gui/node'. Slots may have one too.",
    )
    state: str = Field(default=NORMAL, description="Which state of the piece.")
    texture: str | None = Field(
        default=None,
        description="Icon: a texture made here, by name, or of the game: 'item/apple'.",
    )
    text: str | None = Field(default=None, min_length=1, description="What is written.")
    color: Color | None = Field(
        default=None, description="Of a text or a line. Null: white; a line: light gray."
    )
    shadow: bool = Field(default=True, description="Text with the game's shadow.")
    wrap: int | None = Field(
        default=None, ge=8, description="Text: width in pixels at which it goes to the next line."
    )
    value: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Bar: how full, from 0 to 1. Null: full."
    )
    link: tuple[Name, Name] | None = Field(
        default=None, description="Line: the ids of the two elements it joins."
    )
    route: Literal["straight", "elbow"] = Field(
        default="elbow", description="Line: 'elbow' turns at right angles, 'straight' does not."
    )
    thickness: int = Field(default=2, ge=1, le=16, description="Line: its width in pixels.")
    grid: Size | None = Field(
        default=None, description="Slots: [columns, rows], one every 18 pixels."
    )
    fixed: bool = Field(
        default=False,
        description=(
            "With 'canvas', for elements of the first level: stays on the window while the rest "
            "scrolls (titles, frames, points left)."
        ),
    )
    children: tuple[Element, ...] = Field(
        default=(), description="Elements inside this one, measured from it and drawn over it."
    )

    @model_validator(mode="after")
    def _has_what_it_needs(self) -> Self:
        needed = _NEEDED[self.type]
        if needed is not None and getattr(self, needed) is None:
            msg = f"element {self.id!r}: type={self.type!r} needs {needed!r}"
            raise ValueError(msg)
        if self.type == "line" and self.children:
            msg = f"element {self.id!r}: a line has no children"
            raise ValueError(msg)
        return self

    def everything(self) -> Iterator[Element]:
        """It and all that is inside, in drawing order."""
        yield self
        for child in self.children:
            yield from child.everything()


class Override(DomainModel):
    """What changes in an element to see the screen in another moment."""

    state: str | None = Field(default=None, description="Another state of its piece.")
    text: str | None = Field(default=None, min_length=1, description="Another text.")
    value: float | None = Field(default=None, ge=0.0, le=1.0, description="A bar at another point.")


class ScreenSpec(DomainModel):
    """A screen: where every element is."""

    name: Name = Field(description="snake_case; not the name of a texture.")
    window: Size = Field(
        default=(427, 240),
        description=(
            "[width, height] of the interface: 427x240 is a 1280x720 window at scale 3. At least "
            "320x240."
        ),
    )
    canvas: Size | None = Field(
        default=None,
        description="Size of the content when it is larger than the window and scrolls (a tree).",
    )
    scroll: Offset = Field(
        default=(0, 0), description="[x, y] of the canvas at the top-left corner of the window."
    )
    background: Literal["dim", "dark", "light", "world"] = Field(
        default="dim",
        description=(
            "Behind it, only in the preview: 'dim' (the world darkened, as behind menus), 'dark', "
            "'light', or 'world' for what is over the game."
        ),
    )
    elements: tuple[Element, ...] = Field(
        min_length=1, description="What is on it, from the back to the front."
    )

    @field_validator("window")
    @classmethod
    def _large_enough(cls, value: Size) -> Size:
        if value[0] < SMALLEST[0] or value[1] < SMALLEST[1]:
            msg = f"the game never draws the interface smaller than {SMALLEST[0]}x{SMALLEST[1]}"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _makes_sense(self) -> Self:
        ids = Counter(element.id for element in self.everything())
        twice = [name for name, count in ids.items() if count > 1]
        if twice:
            msg = f"two elements are called {twice[0]!r}: each needs its own id"
            raise ValueError(msg)
        lines = {element.id for element in self.everything() if element.type == "line"}
        for element in self.everything():
            wrong = [end for end in element.link or () if end not in ids or end in lines]
            if wrong:
                msg = f"line {element.id!r} joins {wrong[0]!r}, which is not an element"
                raise ValueError(msg)
        if self.canvas is None and self.scroll != (0, 0):
            msg = "'scroll' needs 'canvas', the size of the content"
            raise ValueError(msg)
        inner = {one.id for top in self.elements for one in top.everything() if one is not top}
        fixed = [one.id for one in self.everything() if one.fixed and one.id in inner]
        if fixed:
            msg = f"'fixed' is for elements of the first level: {fixed[0]!r} moves with its parent"
            raise ValueError(msg)
        return self

    def everything(self) -> Iterator[Element]:
        """Every element, in drawing order."""
        for element in self.elements:
            yield from element.everything()

    @property
    def content(self) -> Size:
        """The size of what is drawn: the canvas, or the window."""
        return self.canvas or self.window

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        """The JSON Schema, with a description on every field."""
        return cls.model_json_schema()


class ScreenResult(DomainModel):
    """What ``preview_screen`` made."""

    name: str = Field(description="Name of the screen.")
    preview_path: Path = Field(description="The screen as the game would show it.")
    screen_path: Path = Field(description="Places and sizes ('<name>.screen.json').")
    issues: tuple[Issue, ...] = Field(default=(), description="What to look at.")
