"""Entity models (moldes): the boxes of a mob and where each face falls on its atlas (SPEC-020).

Coordinates follow Blockbench: one unit is one texture pixel, y goes up with the feet at
``y = 0``, the mob looks towards ``-z`` and ``+x`` is the mob's right side.
"""

import math
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.sizes import MAX_SIZE
from texture_gen.errors import SpecError

# Plain aliases (not ``type``): they stay inline in the JSON Schema, without undocumented $defs.
Vec3 = tuple[float, float, float]
Length = Annotated[
    NonNegativeInt | NonNegativeFloat,
    AfterValidator(lambda value: int(value) if float(value).is_integer() else value),
]
Size3 = tuple[Length, Length, Length]
UV = tuple[NonNegativeInt, NonNegativeInt]


class CubeFace(StrEnum):
    """A face of a box, named from the mob's point of view (``right`` is the mob's right)."""

    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"


class PartFace(StrEnum):
    """Faces a compose layer can target: one face, the ``sides`` strip or ``all`` six."""

    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"
    SIDES = "sides"
    ALL = "all"


class FaceUV(DomainModel):
    """The piece of the atlas one face of a box shows (SPEC-030)."""

    uv: tuple[float, float, float, float] = Field(
        description=(
            "Corners [u0, v0, u1, v1] on the atlas, as Blockbench writes them: u0 > u1 shows the "
            "piece turned over left-right, v0 > v1 top-bottom."
        )
    )
    rotation: Literal[0, 90, 180, 270] = Field(
        default=0, description="Clockwise turn of the piece on the face."
    )


class CubeSpec(DomainModel):
    """One box of a part, with Minecraft's box UV layout (or one piece of the atlas per face)."""

    origin: Vec3 = Field(description="Minimum corner (x, y, z) of the box, in pixels.")
    size: Size3 = Field(
        description=(
            "Width (x), height (y) and depth (z) of the box, in pixels. Prefer whole numbers: the "
            "texture of a side with a fraction rounds down."
        )
    )
    faces: dict[CubeFace, FaceUV] | None = Field(
        default=None,
        description=(
            "Imported models only: the piece of the atlas each face shows; a face left out is "
            "not drawn. Null: the box layout at 'uv'."
        ),
    )
    uv: UV | None = Field(
        default=None,
        description=(
            "Top-left corner (u, v) of the box's layout on the atlas. Null: placed "
            "automatically (new models)."
        ),
    )
    mirror: bool = Field(
        default=False, description="Mirror the texture (left and right faces swap)."
    )
    inflate: float = Field(
        default=0.0, ge=0.0, description="Grow the box by this much on every side (texture kept)."
    )

    @model_validator(mode="after")
    def _one_kind_of_uv(self) -> Self:
        if self.faces is not None and self.uv is not None:
            msg = "a box takes 'uv' (box layout) or 'faces' (one piece per face), not both"
            raise ValueError(msg)
        return self

    @property
    def uv_size(self) -> tuple[int, int, int]:
        """Width, height and depth in texture pixels: whole, and at least 1 unless the side is 0."""
        w, h, d = (0 if side == 0 else max(1, math.floor(side + 1e-6)) for side in self.size)
        return w, h, d

    @property
    def layout(self) -> tuple[int, int]:
        """``uv``, which must be set (see ``pack_uvs``).

        Raises:
            SpecError: The box has no ``uv`` yet.
        """
        if self.uv is None:
            msg = "the box has no 'uv': place the model's boxes first (pack_uvs)"
            raise SpecError(msg)
        return self.uv


class Repeat(DomainModel):
    """Copies of a part: a chain (tail, neck, tentacle) or a row or ring (SPEC-033)."""

    count: int = Field(ge=2, le=32, description="How many in all, the first one included.")
    step: Vec3 = Field(
        default=(0.0, 0.0, 0.0),
        description=(
            "From one joint to the next, with everything straight. A chain bends better when the "
            "boxes are 1 or 2 px longer than the step."
        ),
    )
    rotation: Vec3 = Field(
        default=(0.0, 0.0, 0.0),
        description="Turn (x, y, z) of each copy, in degrees, compared with the one before.",
    )
    end_scale: float = Field(
        default=1.0,
        gt=0.0,
        le=4.0,
        description="Size of the last copy (0.3: a tail that gets thin); the others in between.",
    )
    linked: bool = Field(
        default=True,
        description=(
            "True: a chain, each copy held by the one before. False: all held by 'parent', in a "
            "row (step) or a ring (step 0 and rotation [0, 45, 0], 8 copies)."
        ),
    )
    same_texture: bool = Field(
        default=False, description="Every copy shows the texture of the first (spikes, legs)."
    )

    @model_validator(mode="after")
    def _one_size_one_texture(self) -> Self:
        if self.same_texture and self.end_scale != 1:
            msg = "copies of different sizes cannot share a texture: 'same_texture' or 'end_scale'"
            raise ValueError(msg)
        return self


class PartSpec(DomainModel):
    """A named part of the model (head, body, an arm...): boxes that move together."""

    name: str = Field(pattern=SNAKE_CASE, description="Part name, e.g. 'head', 'left_arm'.")
    pivot: Vec3 = Field(default=(0.0, 0.0, 0.0), description="Point the part rotates around.")
    rotation: Vec3 = Field(
        default=(0.0, 0.0, 0.0), description="Rotation (x, y, z) in degrees, around the pivot."
    )
    cubes: tuple[CubeSpec, ...] = Field(min_length=1, description="The part's boxes.")
    overlay: bool = Field(
        default=False,
        description="Outer layer that may have holes (a hat, a jacket): not every pixel painted.",
    )
    parent: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description=(
            "Part this one is held by: it follows its turns. A repeated part's name means the end "
            "of the chain (or, in a row, one of these on every copy); 'tail_3' is that copy."
        ),
    )
    at: Vec3 | None = Field(
        default=None,
        description=(
            "Instead of 'pivot': the joint, measured from the joint of 'parent' (from the tip, "
            "after a chain). The part's boxes are then measured from its own joint too."
        ),
    )
    repeat: Repeat | None = Field(
        default=None,
        description=(
            "Copies of the part, called 'tail_1', 'tail_2'...; a layer with part 'tail' paints "
            "them all."
        ),
    )
    mirror_as: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description=(
            "Name of a mirrored copy on the other side of x = 0, with the same texture: "
            "'left_wing' for 'right_wing'."
        ),
    )
    texture_from: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description="Show the texture of this other part, whose boxes have the same sizes.",
    )
    copy_of: str | None = Field(
        default=None, pattern=SNAKE_CASE, description="Set by the tool: the part it repeats."
    )

    @model_validator(mode="after")
    def _one_joint(self) -> Self:
        if self.at is None:
            return self
        if self.parent is None:
            msg = f"part {self.name!r}: 'at' is measured from a 'parent': set it, or use 'pivot'"
            raise ValueError(msg)
        if any(self.pivot):
            msg = f"part {self.name!r}: write 'at' or 'pivot', not both"
            raise ValueError(msg)
        return self


class ModelSource(DomainModel):
    """The Blockbench project a model was imported from (SPEC-030)."""

    path: Path = Field(description="Copy of the .bbmodel; its groups and animations are kept.")
    texture: int = Field(default=0, ge=0, description="Index of its texture that is painted.")


class ModelSpec(DomainModel):
    """A model: its parts and the size of the texture atlas they are mapped to."""

    texture_width: PositiveInt | None = Field(
        default=None,
        le=MAX_SIZE,
        description="Atlas width in pixels. Null: the smallest that fits.",
    )
    texture_height: PositiveInt | None = Field(
        default=None,
        le=MAX_SIZE,
        description="Atlas height in pixels. Null: the smallest that fits.",
    )
    parts: tuple[PartSpec, ...] = Field(min_length=1, description="The parts of the model.")
    shared_uv: bool = Field(
        default=False,
        description="Boxes may show the same pixels of the atlas (common in ready-made models).",
    )
    source: ModelSource | None = Field(
        default=None, description="Set by import_model: the project the result is written over."
    )

    @property
    def atlas(self) -> tuple[int, int]:
        """``(height, width)`` of the atlas, which must be set (see ``pack_uvs``).

        Raises:
            SpecError: The size is not set yet.
        """
        if self.texture_height is None or self.texture_width is None:
            msg = "the model has no atlas size yet: place its boxes first (pack_uvs)"
            raise SpecError(msg)
        return self.texture_height, self.texture_width

    @model_validator(mode="after")
    def _unique_parts(self) -> Self:
        names = [part.name for part in self.parts]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            msg = f"part names must be unique, repeated: {', '.join(repeated)}"
            raise ValueError(msg)
        return self

    def part(self, name: str) -> PartSpec:
        """The part called ``name``.

        Raises:
            KeyError: No such part; the message lists the valid ones.
        """
        for part in self.parts:
            if part.name == name:
                return part
        groups = dict.fromkeys(part.copy_of for part in self.parts if part.copy_of is not None)
        valid = ", ".join([*groups, *(part.name for part in self.parts)])
        msg = f"model has no part {name!r}: use one of {valid}"
        raise KeyError(msg)

    def group(self, name: str) -> tuple[PartSpec, ...]:
        """The part called ``name``, or every copy of the repeated part ``name`` (SPEC-033).

        Raises:
            KeyError: No such part; the message lists the valid ones.
        """
        copies = tuple(part for part in self.parts if part.copy_of == name)
        return copies or (self.part(name),)


FaceRect = tuple[int, int, int, int]


class CubeInfo(DomainModel):
    """Where the faces of one box fall on the atlas (what list_models shows)."""

    index: int = Field(ge=0, description="Box index inside the part ('cube' of a layer).")
    size: Size3 = Field(description="Width, height and depth of the box.")
    faces: dict[CubeFace, FaceRect] = Field(
        description="Atlas rectangle [u, v, width, height] of each face; a layer with 'part' "
        "and 'face' draws in that face's own coordinates (0..width-1, 0..height-1)."
    )
    sides: FaceRect | None = Field(
        default=None,
        description="Rectangle of the four sides as one strip ('sides'); null: they are apart.",
    )
    turned: dict[CubeFace, str] = Field(
        default_factory=dict,
        description="Faces that show their rectangle turned over or rotated (imported models).",
    )


class PartInfo(DomainModel):
    """A part of a model and its boxes."""

    name: str = Field(description="Part name, for a layer's 'part'.")
    overlay: bool = Field(description="Outer layer that may have holes.")
    cubes: tuple[CubeInfo, ...] = Field(description="The part's boxes.")


class ModelInfo(DomainModel):
    """A model the tool can paint (compose.model)."""

    name: str = Field(description="Model name, for compose.model.")
    texture: str | None = Field(
        description=(
            "Vanilla texture it replaces, e.g. 'entity/zombie/zombie', or the sprite with the "
            "texture of an imported model (null: it had none)."
        )
    )
    width: int = Field(description="Atlas width in pixels.")
    height: int = Field(description="Atlas height in pixels.")
    parts: tuple[PartInfo, ...] = Field(description="The parts, with the face rectangles.")


class ModelImport(DomainModel):
    """What ``import_model`` returns (SPEC-030)."""

    model: ModelInfo = Field(description="The parts and where their faces are on the atlas.")
    bounds: dict[str, tuple[Vec3, Vec3]] = Field(
        description="Lowest and highest corner of every part in the model's space, as it stands."
    )
    animations: tuple[str, ...] = Field(default=(), description="Animations kept in the file.")
    notes: tuple[str, ...] = Field(default=(), description="What was changed or left out.")
    preview_path: Path = Field(description="Sheet: the atlas and the model in 3D.")
