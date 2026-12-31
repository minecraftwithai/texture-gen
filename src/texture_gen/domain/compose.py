"""``ComposeSpec``: a texture drawn as layers of grids and shapes (SPEC-018, SPEC-022).

A ``grid`` is free drawing: rows of text where each character is one pixel, with the colors in
``legend``. The other shapes are filled with a material.

Coordinates are texture pixels: ``(0, 0)`` is the top-left corner of the canvas, x grows to the
right and y down. Area shapes (``rect``, ``ellipse``, ``polygon``) cover the pixels whose center
falls inside them; ``line`` and ``pixels`` take pixel indices (``[3, 5]`` is the pixel in column 3,
row 5).
"""

import re
from collections import Counter
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import (
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE, Color, check_visible
from texture_gen.domain.model import ModelSpec, PartFace
from texture_gen.domain.sprite import EMPTY_CELL, LegendKey, SpriteShape
from texture_gen.domain.types import Face

PATTERN_PATTERN = r"^(flat|noise|vanilla:(block|item)/[a-z0-9_]+(/[a-z0-9_]+)*)$"
VANILLA_PATTERN_PREFIX = "vanilla:"
REF_PREFIX = "ref:"
REF_PATTERN = r"^ref:[0-9]+$"
_MIN_STEP = 1e-6
_FACE_COVERAGE = frozenset({Face.TOP, Face.SIDE})
_HEX_LIKE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")

# Plain aliases (not ``type``): they stay inline in the JSON Schema, without undocumented $defs.
Point = tuple[float, float]
PixelPoint = tuple[int, int]
Share = Annotated[float, Field(ge=0.0, le=1.0)]
RefColor = Annotated[str, Field(pattern=REF_PATTERN)]
"""A color group of the reference image, ``'ref:N'`` (SPEC-019)."""


def ref_index(color: object) -> int | None:
    """``N`` of a ``'ref:N'`` color, else ``None``."""
    if isinstance(color, str) and color.startswith(REF_PREFIX):
        return int(color.removeprefix(REF_PREFIX))
    return None


class MaterialSpec(DomainModel):
    """A material: a color ramp in the Minecraft style and a drawing that picks its shades."""

    color: Color | RefColor = Field(
        description=(
            "Base (middle) tone of the material's ramp: '#RRGGBB', or 'ref:N' for color group N "
            "of the reference image (see analyze_reference). '#RRGGBBAA' makes every shade "
            "see-through (ice, ghosts)."
        )
    )
    shades: int = Field(
        default=4,
        ge=1,
        le=8,
        description="Shades of the ramp, dark to light. 1: only 'color', exactly as written.",
    )
    hue_shift: float = Field(
        default=0.08,
        ge=0.0,
        le=0.5,
        description="Hue rotation at the ends of the ramp: cooler shadows, warmer lights.",
    )
    contrast: float = Field(
        default=1.0, gt=0.0, le=3.0, description="Lightness spread of the ramp (1 = default)."
    )
    pattern: str = Field(
        default="flat",
        pattern=PATTERN_PATTERN,
        description=(
            "Drawing that picks the shade of each pixel. 'flat': the base tone; 'noise': soft "
            "random variation (from the seed); 'vanilla:<texture>': the light and dark drawing "
            "of a vanilla texture, tiled, e.g. 'vanilla:block/cobblestone' (cracked stone), "
            "'vanilla:block/oak_planks' (wood grain), 'vanilla:block/iron_block' (metal)."
        ),
    )
    pattern_strength: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="How much the pattern varies the shades: 0 = only the base tone, 1 = all.",
    )
    emissive: bool = Field(
        default=False,
        description=(
            "Entities: also write this material's pixels to '<name>_emissive.png', the layer "
            "that glows in the dark (eyes, cracks with light)."
        ),
    )

    @field_validator("color")
    @classmethod
    def _visible_color(cls, value: Color | str) -> Color | str:
        if isinstance(value, Color):
            check_visible(value, "material color")
        return value


class Fill(DomainModel):
    """The whole canvas."""

    type: Literal["fill"] = Field(default="fill", description="Shape kind.")


class Rect(DomainModel):
    """Rectangle from ``(x, y)`` (top-left corner) with ``width × height`` pixels."""

    type: Literal["rect"] = Field(default="rect", description="Shape kind.")
    x: float = Field(description="Left edge, in pixels.")
    y: float = Field(description="Top edge, in pixels.")
    width: PositiveFloat = Field(description="Width in pixels.")
    height: PositiveFloat = Field(description="Height in pixels.")


class Ellipse(DomainModel):
    """Ellipse centered at ``(cx, cy)`` (e.g. 8, 8 is the middle of a 16 px canvas)."""

    type: Literal["ellipse"] = Field(default="ellipse", description="Shape kind.")
    cx: float = Field(description="Center x, in pixels.")
    cy: float = Field(description="Center y, in pixels.")
    rx: PositiveFloat = Field(description="Horizontal radius, in pixels.")
    ry: PositiveFloat = Field(description="Vertical radius, in pixels.")


class Polygon(DomainModel):
    """Closed polygon through corner coordinates (even-odd rule)."""

    type: Literal["polygon"] = Field(default="polygon", description="Shape kind.")
    points: tuple[Point, ...] = Field(
        min_length=3, description="Vertices [[x, y], ...], at least 3, in pixel coordinates."
    )


class Line(DomainModel):
    """Polyline through pixel centers: [[1, 14], [14, 1]] is a one-pixel diagonal."""

    type: Literal["line"] = Field(default="line", description="Shape kind.")
    points: tuple[Point, ...] = Field(
        min_length=2, description="Pixels [[x, y], ...] the line goes through, at least 2."
    )
    width: PositiveFloat = Field(default=1.0, description="Line width in pixels.")


class Pixels(DomainModel):
    """Single pixels: an escape hatch for details (eyes, sparkles)."""

    type: Literal["pixels"] = Field(default="pixels", description="Shape kind.")
    points: tuple[PixelPoint, ...] = Field(
        min_length=1, description="Pixels [[x, y], ...] to paint."
    )


class Region(DomainModel):
    """Pixels where the reference image is one of the given color groups (SPEC-019).

    The image is stretched over the box (default: the whole canvas) and each pixel takes the
    group with the most area in it.
    """

    type: Literal["region"] = Field(default="region", description="Shape kind.")
    colors: tuple[NonNegativeInt, ...] = Field(
        min_length=1, description="Color groups of the reference, e.g. [0, 2]."
    )
    x: int | None = Field(default=None, description="Left edge of the box, in pixels.")
    y: int | None = Field(default=None, description="Top edge of the box, in pixels.")
    width: PositiveInt | None = Field(default=None, description="Box width in pixels.")
    height: PositiveInt | None = Field(default=None, description="Box height in pixels.")

    @model_validator(mode="after")
    def _whole_box(self) -> Self:
        given = [v is not None for v in (self.x, self.y, self.width, self.height)]
        if any(given) and not all(given):
            msg = "a region box needs all of x, y, width and height (or none: the whole canvas)"
            raise ValueError(msg)
        return self

    @property
    def box(self) -> tuple[int, int, int, int] | None:
        """``(x, y, width, height)``, or ``None`` for the whole canvas."""
        if self.x is None or self.y is None or self.width is None or self.height is None:
            return None
        return self.x, self.y, self.width, self.height


def _same_length(texts: tuple[str, ...], field: str, one: str, example: str) -> tuple[str, ...]:
    """``texts`` if they all have the same length (at least 1), else an error listing the others."""
    expected = Counter(len(text) for text in texts).most_common(1)[0][0]
    if expected == 0:
        msg = f"the {field} are empty: write one character per pixel, e.g. {example}"
        raise ValueError(msg)
    wrong = [
        f"{field}[{index}] has {len(text)} characters"
        for index, text in enumerate(texts)
        if len(text) != expected
    ]
    if wrong:
        msg = f"every {one} needs the same width: {', '.join(wrong)}, expected {expected}"
        raise ValueError(msg)
    return texts


class Grid(DomainModel):
    """Free drawing: rows of text, one character per pixel, colored by ``compose.legend``.

    ``.`` paints nothing, so the layers below show through.
    """

    type: Literal["grid"] = Field(default="grid", description="Shape kind.")
    rows: tuple[str, ...] = Field(
        min_length=1,
        description=(
            "The drawing, top to bottom, e.g. ['.kk.', 'krrk', '.kk.']. Every row has the same "
            "number of characters; each one is a key of 'legend', or '.' for no paint."
        ),
    )
    x: int = Field(default=0, description="Left edge of the drawing, in pixels.")
    y: int = Field(default=0, description="Top edge of the drawing, in pixels.")

    @field_validator("rows")
    @classmethod
    def _same_width(cls, rows: tuple[str, ...]) -> tuple[str, ...]:
        """Miscounted rows are errors: padding them in silence would hide the mistake."""
        return _same_length(rows, "rows", "row", "['.kk.', 'krrk']")

    @property
    def width(self) -> int:
        """Columns of the drawing."""
        return len(self.rows[0])

    @property
    def height(self) -> int:
        """Rows of the drawing."""
        return len(self.rows)


class Band(DomainModel):
    """A cross-section carried along a straight axis: blades, handles, rods, beams (SPEC-023).

    The section is what one column of the image reads from top to bottom, one character per
    pixel (one row, left to right, when the axis is closer to vertical). Its middle is on the
    axis, so the first character is on the side of the light.
    """

    type: Literal["band"] = Field(default="band", description="Shape kind.")
    start: PixelPoint = Field(description="Pixel [x, y] of the axis where it starts.")
    end: PixelPoint = Field(description="Pixel [x, y] of the axis where it ends (the tip).")
    sections: tuple[str, ...] = Field(
        min_length=1,
        description=(
            "The cross-section, in characters of 'legend', light side first, e.g. "
            "['lwmddk'] (bright edge to dark edge). '.' paints nothing. Several sections of the "
            "same length are used in turn, one per pixel of advance from 'start': bands of a "
            "handle, engravings."
        ),
    )
    tip: float = Field(
        default=0.0,
        ge=0.0,
        description=(
            "Length in pixels of the point at 'end': the band narrows to the axis and its edge "
            "characters follow the outline. 0: a straight end."
        ),
    )

    @field_validator("sections")
    @classmethod
    def _same_width(cls, sections: tuple[str, ...]) -> tuple[str, ...]:
        return _same_length(sections, "sections", "section", "['lmmd']")

    @model_validator(mode="after")
    def _has_an_axis(self) -> Self:
        if self.start == self.end:
            msg = "'start' and 'end' are the same pixel: a band needs a direction"
            raise ValueError(msg)
        return self


class Taper(DomainModel):
    """A shape that thickens and thins along an axis: clubs, horns, bottles, teeth (SPEC-028).

    It is worked out, not counted: both sides of the axis always match.
    """

    type: Literal["taper"] = Field(default="taper", description="Shape kind.")
    points: tuple[Point, ...] = Field(
        min_length=2,
        description=(
            "Pixels [[x, y], ...] the axis goes through, from start to end; 3 or more make a "
            "curve (a horn). [7.5, 0] is between columns 7 and 8, for an even width."
        ),
    )
    widths: tuple[tuple[Share, NonNegativeFloat], ...] = Field(
        min_length=1,
        description=(
            "Width in pixels at points of the axis, [[position from 0 (start) to 1 (end), "
            "width], ...], e.g. [[0, 2], [0.5, 3], [0.8, 7], [1, 6]]. Measured across the axis."
        ),
    )
    section: str = Field(
        min_length=1,
        description=(
            "Tones across the shape in characters of 'legend', light side (top left) first, "
            "e.g. 'lmmd'. They stretch and shrink with the width. '.' paints nothing."
        ),
    )
    outline: str | None = Field(
        default=None,
        min_length=1,
        max_length=2,
        description=(
            "Character of the 1 px edge, or two: the light side's and the dark side's, e.g. "
            "'ok'. Where the shape is a thin line there is no edge. Null: no edge."
        ),
    )
    smooth: bool = Field(
        default=True,
        description="Curve between the points and between the widths. False: straight pieces.",
    )
    cap: Literal["flat", "round"] = Field(
        default="flat", description="Both ends: cut straight, or rounded beyond the axis."
    )

    @field_validator("points")
    @classmethod
    def _has_an_axis(cls, points: tuple[Point, ...]) -> tuple[Point, ...]:
        if len(set(points)) == 1:
            msg = "every point of the axis is the same: a taper needs a direction"
            raise ValueError(msg)
        return points

    @field_validator("widths")
    @classmethod
    def _positions_go_up(
        cls, widths: tuple[tuple[float, float], ...]
    ) -> tuple[tuple[float, float], ...]:
        at = [position for position, _ in widths]
        if any(b - a < _MIN_STEP for a, b in pairwise(at)):
            msg = f"the positions of 'widths' must go up from 0 to 1, got {at}"
            raise ValueError(msg)
        if all(width == 0 for _, width in widths):
            msg = "every width is 0: the shape would be empty"
            raise ValueError(msg)
        return widths


class Area(DomainModel):
    """A block inside a part, in shares of its size (SPEC-034)."""

    x: tuple[Share, Share] = Field(default=(0.0, 1.0), description="[from, to]; 0: mob's left.")
    y: tuple[Share, Share] = Field(default=(0.0, 1.0), description="[from, to]; 0: the lowest.")
    z: tuple[Share, Share] = Field(default=(0.0, 1.0), description="[from, to]; 0: the front.")

    @model_validator(mode="after")
    def _goes_up(self) -> Self:
        for name, (low, high) in (("x", self.x), ("y", self.y), ("z", self.z)):
            if low >= high:
                msg = f"area.{name} goes from the smaller to the larger number, got {[low, high]}"
                raise ValueError(msg)
        return self


class Coat(DomainModel):
    """One drawing over every face of a part, that goes on around the corners (SPEC-034).

    Each pixel is painted by where it is on the straight model: skin, fur, armor, bark, stone.
    """

    type: Literal["coat"] = Field(default="coat", description="Shape kind.")
    pattern: Literal["gradient", "scales", "plates", "spots"] = Field(
        description=(
            "'gradient': one tone after the other (dark back to light side; a light belly, with "
            "'area'); 'scales': rows of round scales; 'plates': uneven pieces with a seam (stone, "
            "armor, cracked skin); 'spots': scattered dots."
        )
    )
    tones: str = Field(
        min_length=1,
        description=(
            "Characters of 'legend'. Gradient: from its start to its end. The others: from the "
            "edge of each piece to its middle. '.' paints nothing: scales 'k..' draw only the "
            "edges over the layers below."
        ),
    )
    toward: Literal["down", "up", "front", "back", "left", "right"] = Field(
        default="down", description="Where the gradient goes, or the tips of the scales point."
    )
    size: float = Field(
        default=4.0,
        ge=1.0,
        le=64.0,
        description="Pixels of a scale, plate or spot; in a gradient, how tall the teeth are.",
    )
    spacing: PositiveFloat | None = Field(
        default=None, description="Spots: least distance between two. Null: 3 times 'size'."
    )
    edge: Literal["jagged", "straight", "dither"] = Field(
        default="jagged", description="Gradient: how one tone turns into the next."
    )
    area: Area = Field(
        default=Area(),
        description="Only this block of the part: a belly is {'y': [0, 0.3]}. Default: all of it.",
    )
    span: Literal["part", "group"] = Field(
        default="part",
        description=(
            "Shares are of each copy of a repeated part, or of the whole 'group' (a gradient "
            "from the start of a tail to its tip)."
        ),
    )


class Web(DomainModel):
    """A skin stretched between ribs: wings, fins, leaves, sails, crests (SPEC-035)."""

    type: Literal["web"] = Field(default="web", description="Shape kind.")
    ribs: tuple[Annotated[tuple[PixelPoint, ...], Field(min_length=2)], ...] = Field(
        min_length=2,
        description=(
            "The ribs, each beside the next one, as pixels from its root to its tip: "
            "[[[0, 2], [12, 0]], [[0, 4], [13, 7]], [[0, 6], [9, 13]]]. 3 or more pixels bend it."
        ),
    )
    tones: str = Field(
        min_length=1,
        description=(
            "The skin from the roots to the outer edge, in characters of 'legend'. '.' paints "
            "nothing: '..d' only darkens the edge."
        ),
    )
    rib: str = Field(
        default="",
        description="The ribs from root to tip, in characters of 'legend'. Empty: no line.",
    )
    dip: Share = Field(
        default=0.25,
        description="How far the edge comes in between two tips: 0 straight, 1 up to the roots.",
    )
    edge: Literal["smooth", "ragged"] = Field(
        default="smooth", description="'ragged': an old, torn edge."
    )

    @field_validator("ribs")
    @classmethod
    def _ribs_have_length(
        cls, ribs: tuple[tuple[PixelPoint, ...], ...]
    ) -> tuple[tuple[PixelPoint, ...], ...]:
        for index, rib in enumerate(ribs):
            if len(set(rib)) == 1:
                msg = f"ribs[{index}] is a single pixel: write its root and its tip"
                raise ValueError(msg)
        return ribs


Shape = Annotated[
    Fill
    | Rect
    | Ellipse
    | Polygon
    | Line
    | Pixels
    | Region
    | Grid
    | Band
    | Taper
    | Web
    | Coat
    | SpriteShape,
    Field(discriminator="type"),
]
Drawing = Grid | Band | Taper | Web | Coat
"""Shapes written with characters of ``compose.legend``."""


def drawing_text(shape: Drawing) -> tuple[str, ...]:
    """The characters of a drawing: rows of a grid, sections of a band, tones of a taper."""
    match shape:
        case Grid():
            return shape.rows
        case Band():
            return shape.sections
        case Taper():
            return (shape.section, shape.outline or "")
        case Web():
            return (shape.tones, shape.rib)
        case Coat():
            return (shape.tones,)


def _place(shape: Drawing, text: int, character: int) -> str:
    """Where a character of :func:`drawing_text` is, in the words of the shape's fields."""
    match shape:
        case Grid():
            return f"row {text}, column {character}"
        case Band():
            return f"section {text}, character {character}"
        case Taper():
            return f"'{('section', 'outline')[text]}', character {character}"
        case Web():
            return f"'{('tones', 'rib')[text]}', character {character}"
        case Coat():
            return f"'tones', character {character}"


class LayerSpec(DomainModel):
    """One layer: a grid, or a shape painted with a material (or erased), over the ones before."""

    shape: Shape = Field(
        default_factory=Fill,
        description=(
            "What to paint, by 'type': 'grid' (free drawing, one character per pixel), 'band' (a "
            "cross-section along an axis: blades, handles), 'taper' (thickens and thins along an "
            "axis: clubs, horns, bottles), 'web' (skin between ribs: wings, fins, leaves), 'coat' "
            "(with 'part': gradient, scales, plates or spots over all its faces at once), "
            "'sprite' (a ready-made drawing: imported pixel art or a game texture, to edit) or a "
            "shape filled with 'material': fill, rect, ellipse, polygon, line, pixels or region."
        ),
    )
    material: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description=(
            "Name of a material in 'materials'. Required, except with 'erase' or a 'grid', "
            "'band', 'taper', 'web', 'coat' or 'sprite' shape (they bring their colors)."
        ),
    )
    shading: Literal["flat", "bevel", "dome"] = Field(
        default="flat",
        description=(
            "Light from the top left. 'flat': only the pattern; 'bevel': lighter top/left edge, "
            "darker bottom/right edge; 'dome': lighter toward the top left of the shape."
        ),
    )
    mirror: Literal["none", "x", "y"] = Field(
        default="none",
        description="Also paint the shape mirrored left-right ('x') or top-bottom ('y').",
    )
    erase: bool = Field(default=False, description="Make the shape transparent instead.")
    part: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description=(
            "Entities: paint on this part of the model (see list_models). The shape's "
            "coordinates are then local to each face: (0, 0) is the face's top-left pixel."
        ),
    )
    face: PartFace = Field(
        default=PartFace.ALL,
        description=(
            "With 'part': which face of its boxes: front, back, left, right, top, bottom, "
            "'sides' (the four sides as one strip) or 'all' (each face on its own)."
        ),
    )
    cube: NonNegativeInt | None = Field(
        default=None, description="With 'part': only this box of the part (default: all)."
    )
    through: bool = Field(
        default=False,
        description=(
            "With 'part' and one 'face': paint the opposite face too, turned over, as if the "
            "drawing went through. For boxes with a side of 0: wings, fins, leaves."
        ),
    )

    @model_validator(mode="after")
    def _material_or_erase(self) -> Self:
        if self.erase and self.material is not None:
            msg = "an erase layer takes no 'material': remove it, or set erase to false"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _grid_brings_its_colors(self) -> Self:
        if not isinstance(self.shape, Drawing | SpriteShape):
            return self
        if self.material is not None:
            source = "'legend'" if isinstance(self.shape, Drawing) else "the sprite"
            msg = (
                f"a {self.shape.type!r} layer takes its colors from {source}: remove "
                "'material' (a legend character can name a material)"
            )
            raise ValueError(msg)
        if self.shading != "flat":
            msg = (
                f"'shading' does not apply to a {self.shape.type!r} layer: draw the light and "
                "shadow in it"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _face_needs_part(self) -> Self:
        if self.part is None and (self.face is not PartFace.ALL or self.cube is not None):
            msg = "'face' and 'cube' choose where on a part to paint: set 'part' too"
            raise ValueError(msg)
        if self.through and (self.part is None or self.face in (PartFace.ALL, PartFace.SIDES)):
            msg = "'through' paints two opposite faces: set 'part' and one of the six in 'face'"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _coat_covers_a_part(self) -> Self:
        if not isinstance(self.shape, Coat):
            return self
        if self.part is None:
            msg = "a 'coat' goes around the boxes of a model: set 'part' (or draw with a 'grid')"
            raise ValueError(msg)
        if self.mirror == "y":
            msg = "a 'coat' takes mirror 'x' (both sides of the mob the same) or 'none', not 'y'"
            raise ValueError(msg)
        return self


MaterialName = Annotated[str, Field(pattern=SNAKE_CASE)]
ModelName = Annotated[str, Field(pattern=SNAKE_CASE)]
LegendValue = Color | RefColor | MaterialName


class ReferenceGuide(DomainModel):
    """Reference image that guides a compose texture (SPEC-019): colors and regions, not pixels."""

    path: Path = Field(description="Path to the reference image (PNG, JPG or WebP).")
    background: Literal["auto", "none", "alpha", "border_flood", "rembg"] = Field(
        default="auto",
        description="Background removal, as in mode='reference' ('auto': alpha or border color).",
    )
    crop: Literal["auto", "none", "center"] = Field(
        default="auto", description="Cropping, as in mode='reference' ('auto': items only)."
    )
    padding: float = Field(
        default=0.0, ge=0.0, le=0.5, description="Margin around the cropped subject."
    )
    colors: int = Field(
        default=6, ge=2, le=16, description="Color groups to split the image into ('ref:N')."
    )


ONE_DRAWING = "set exactly one of 'layers' (one drawing) or 'faces' (a block's faces differ)"


class ComposeSpec(DomainModel):
    """A texture made of layers (mode='compose'): the way to create new things.

    Draw freely with 'grid' layers and a legend of exact colors; use materials (vanilla drawing
    + a color ramp) and shapes for backgrounds and large areas. Layers are painted in order, so
    later ones cover earlier ones.
    """

    legend: dict[LegendKey, LegendValue] = Field(
        default_factory=dict,
        description=(
            "What each character of the 'grid', 'band', 'taper', 'web' and 'coat' layers "
            "paints: an exact color "
            "'#RRGGBB' ('#RRGGBBAA' for see-through pixels, e.g. '#7fd6ff66' for glass: they "
            "replace what is below, they do not mix with it), 'ref:N' (color group N of the "
            "reference image) or the name of a material, e.g. {'k': '#4a0f1c', 'r': '#b3283a', "
            "'s': 'stone'}. '.' is always empty."
        ),
    )
    materials: dict[MaterialName, MaterialSpec] = Field(
        default_factory=dict,
        description=(
            "Named materials, e.g. {'stone': {...}, 'ruby': {...}}. Optional when 'legend' has "
            "the colors."
        ),
    )
    layers: tuple[LayerSpec, ...] = Field(
        default=(),
        description="Layers, painted in order (later ones on top). Or use 'faces' for a block.",
    )
    faces: dict[Face, Annotated[tuple[LayerSpec, ...], Field(min_length=1)]] = Field(
        default_factory=dict,
        description=(
            "Blocks whose faces differ (grass, logs, furnaces): the layers of each face, instead "
            "of 'layers'. Needs 'all', or both 'top' and 'side'. A specific face overrides "
            "'all'; 'bottom' falls back to 'top', 'front'/'back' to 'side'."
        ),
    )
    reference: ReferenceGuide | None = Field(
        default=None,
        description=(
            "Image to follow: enables 'ref:N' colors and 'region' shapes, and adds a "
            "REFERENCE | RESULT row and 'reference_distance' to the report."
        ),
    )
    model: ModelName | ModelSpec | None = Field(
        default=None,
        description=(
            "Entities (required with kind='entity'): the model to paint. A vanilla model by name "
            "('iron_golem', 'zombie', 'creeper'; see list_models), or a new one: {'parts': "
            "[{'name': 'body', 'pivot': [0, 12, 0], 'cubes': [{'origin': [-4, 6, -3], "
            "'size': [8, 12, 6]}]}]}, its boxes placed on the atlas automatically. The atlas "
            "takes the model's size; a '<name>.bbmodel' for Blockbench is written too. Items: the "
            "model in the hand. Blocks: boxes from [0, 0, 0] to [16, 16, 16], y=0 on the ground, "
            "the front to -z."
        ),
    )
    version: str | None = Field(
        default=None,
        description=(
            "Minecraft version of the 'vanilla:' patterns. Null: the newest installed; it is "
            "pinned when generating, so the saved spec reproduces the texture."
        ),
    )

    @property
    def is_drawn(self) -> bool:
        """Whether some layer is a drawing (grid, band, taper, sprite), kept as written."""
        return any(
            isinstance(layer.shape, Drawing | SpriteShape) for _, layer in self.named_layers()
        )

    def named_layers(self) -> list[tuple[str, LayerSpec]]:
        """Every layer with its place in the spec: ``'layers[0]'`` or ``'faces.top[0]'``."""
        named = [(f"layers[{index}]", layer) for index, layer in enumerate(self.layers)]
        for face, layers in self.faces.items():
            named += [(f"faces.{face}[{index}]", layer) for index, layer in enumerate(layers)]
        return named

    def by_face(self) -> dict[Face, Self]:
        """One spec with plain ``layers`` per face to paint (``all`` without ``faces``)."""
        if not self.faces:
            return {Face.ALL: self}
        return {
            face: self.model_copy(update={"layers": layers, "faces": {}})
            for face, layers in self.faces.items()
        }

    @field_validator("legend", mode="before")
    @classmethod
    def _legend_values(cls, value: Any) -> Any:
        """One clear error per bad value, instead of one per member of the union."""
        if not isinstance(value, dict):
            return value
        for key, paint in value.items():
            if isinstance(paint, Color):
                continue
            text = paint if isinstance(paint, str) else ""
            if not (
                _HEX_LIKE.fullmatch(text)
                or re.fullmatch(REF_PATTERN, text)
                or re.fullmatch(SNAKE_CASE, text)
            ):
                msg = (
                    f"legend {key!r}: {paint!r} is not valid, use a color '#RRGGBB', 'ref:N' or "
                    "the name of a material"
                )
                raise ValueError(msg)
        return value

    @field_validator("legend")
    @classmethod
    def _visible_legend(cls, value: dict[str, LegendValue]) -> dict[str, LegendValue]:
        for key, paint in value.items():
            if isinstance(paint, Color):
                check_visible(paint, f"legend {key!r}")
        return value

    @model_validator(mode="after")
    def _layers_xor_faces(self) -> Self:
        if self.layers and self.faces:
            raise ValueError(ONE_DRAWING)
        missing = _FACE_COVERAGE - self.faces.keys()
        if self.faces and Face.ALL not in self.faces and missing:
            names = ", ".join(sorted(f"'{face}'" for face in missing))
            msg = f"'faces' needs 'all', or both 'top' and 'side' (missing {names})"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _something_to_paint_with(self) -> Self:
        has_sprite = any(isinstance(layer.shape, SpriteShape) for _, layer in self.named_layers())
        painted = bool(self.named_layers())  # else the drawings are elsewhere in the spec
        if painted and not self.materials and not self.legend and not has_sprite:
            msg = "set 'legend' (the colors of 'grid' layers) or 'materials' (for shapes), or both"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _legend_uses_known_materials(self) -> Self:
        for key, paint in self.legend.items():
            if isinstance(paint, Color) or ref_index(paint) is not None:
                continue
            if paint not in self.materials:
                known = ", ".join(f"'{name}'" for name in self.materials) or "none is defined"
                msg = f"legend {key!r} names material {paint!r}, which does not exist: {known}"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _grids_use_the_legend(self) -> Self:
        known = ", ".join(f"'{key}'" for key in self.legend) or "it is empty"
        for where, layer in self.named_layers():
            if not isinstance(layer.shape, Drawing) or layer.erase:
                continue
            for y, row in enumerate(drawing_text(layer.shape)):
                for x, char in enumerate(row):
                    if char != EMPTY_CELL and char not in self.legend:
                        msg = (
                            f"{where} uses {char!r} at {_place(layer.shape, y, x)}, which is not "
                            f"in 'legend' ({known}); use '.' for no paint"
                        )
                        raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _references_need_an_image(self) -> Self:
        if self.reference is not None:
            return self
        for key, paint in self.legend.items():
            if ref_index(paint) is not None:
                msg = (
                    f"legend {key!r} uses {paint!r}, which needs 'reference' (the image whose "
                    "color groups 'ref:N' refers to)"
                )
                raise ValueError(msg)
        for name, material in self.materials.items():
            if ref_index(material.color) is not None:
                msg = (
                    f"material {name!r} uses {material.color!r}, which needs 'reference' "
                    "(the image whose color groups 'ref:N' refers to)"
                )
                raise ValueError(msg)
        for where, layer in self.named_layers():
            if isinstance(layer.shape, Region):
                msg = f"{where} is a 'region' shape, which needs 'reference' (an image)"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _parts_need_a_model(self) -> Self:
        if self.model is not None:
            return self
        for where, layer in self.named_layers():
            if layer.part is not None:
                msg = f"{where} paints part {layer.part!r}, which needs 'model'"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _layers_use_known_materials(self) -> Self:
        known = ", ".join(f"'{name}'" for name in self.materials)
        for where, layer in self.named_layers():
            if isinstance(layer.shape, Drawing | SpriteShape):
                continue
            if layer.material is None and not layer.erase:
                msg = f"{where} needs 'material' (one of {known}) or erase: true"
                raise ValueError(msg)
            if layer.material is not None and layer.material not in self.materials:
                msg = (
                    f"{where} uses material {layer.material!r}, which is not defined: "
                    f"use one of {known}"
                )
                raise ValueError(msg)
        return self
