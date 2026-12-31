"""Particles: small images and the numbers of how they move (SPEC-040).

Distances are in blocks and times in ticks (20 per second).
"""

from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Color
from texture_gen.domain.compose import LayerSpec
from texture_gen.domain.model import Vec3

FORMAT = 1
"""Version of the ``particle_motion`` files. It goes up when their meaning changes."""
PARTICLE_SIZE = 8
"""Side of a particle when the spec does not say: the most common one in the game."""
MAX_FRAMES = 32

Share = Annotated[float, Field(ge=0.0, le=1.0)]
Curve = tuple[tuple[Share, Annotated[float, Field(ge=0.0)]], ...]
Range = tuple[float, float]


def _ordered(points: tuple[tuple[float, object], ...], name: str) -> None:
    if any(after[0] <= before[0] for before, after in pairwise(points)):
        msg = f"the points of {name!r} go from the birth (0) to the end (1), each after the last"
        raise ValueError(msg)


class Emitter(DomainModel):
    """Where particles are born, around the point the code asks for."""

    shape: Literal["point", "sphere", "ring", "box", "line"] = Field(
        default="point",
        description=(
            "'point'; 'sphere': on its surface; 'ring': on a circle lying flat; 'box': anywhere "
            "inside; 'line': along the diagonal of 'size' ([0, 2, 0]: a column 2 blocks tall)."
        ),
    )
    size: Vec3 = Field(
        default=(0.0, 0.0, 0.0), description="Whole width, height and depth, in blocks."
    )
    count: int = Field(default=8, ge=1, le=500, description="Particles per burst.")
    every: int | None = Field(
        default=None, ge=1, description="Ticks between bursts. Null: only one."
    )


class ParticleMotion(DomainModel):
    """How the particles are born, move, change and go away.

    Each tick: the speed falls by ``0.04 × gravity``, the particle moves, it turns ``swirl``
    around the center, and the speed is multiplied by ``drag``.
    """

    emitter: Emitter = Field(default_factory=Emitter, description="Where they are born.")
    lifetime: tuple[int, int] = Field(
        default=(15, 25), description="Shortest and longest life, in ticks (20 = 1 second)."
    )
    direction: Literal["outward", "inward", "up", "given"] = Field(
        default="outward",
        description=(
            "Where they go at first: away from the center, to it, up, or 'velocity' ('given'). "
            "From a point, 'outward' is any direction."
        ),
    )
    velocity: Vec3 | None = Field(
        default=None, description="With direction='given': [x, y, z] in blocks per tick."
    )
    speed: Range = Field(
        default=(0.02, 0.05),
        description="Slowest and fastest, in blocks per tick (0.05 = 1 block per second).",
    )
    spread: float = Field(
        default=0.0, ge=0.0, le=180.0, description="Degrees they may stray from the direction."
    )
    gravity: float = Field(
        default=0.0,
        ge=-10.0,
        le=10.0,
        description="1 falls like the game's heavy particles; negative rises (smoke: -0.1).",
    )
    drag: float = Field(
        default=0.98, ge=0.0, le=1.0, description="Share of the speed kept after each tick."
    )
    swirl: float = Field(
        default=0.0,
        ge=-90.0,
        le=90.0,
        description="Degrees per tick around the vertical line through the center.",
    )
    spin: Range = Field(
        default=(0.0, 0.0), description="Turn of the image itself, degrees per tick, from-to."
    )
    scale: Curve = Field(
        default=((0.0, 1.0), (1.0, 1.0)),
        min_length=1,
        description=(
            "Size along the life, [[share of the life, size], ...]. 1: its pixels are as large "
            "as the ones of a block, so 8x8 is half a block. The game's flame is about 0.5."
        ),
    )
    alpha: Curve = Field(
        default=((0.0, 1.0), (1.0, 0.0)),
        min_length=1,
        description="Opacity along the life, the same way, from 0 to 1.",
    )
    tint: tuple[tuple[Share, Color], ...] = Field(
        default=(),
        description=(
            "Color multiplied over the image along the life, [[0, '#ffe080'], [1, '#c02010']]. "
            "The drawing should then be light gray. Empty: its own colors."
        ),
    )
    frames: Literal["age", "random", "loop"] = Field(
        default="age",
        description=(
            "'age': all the frames along the life; 'random': one for each particle; 'loop': over "
            "and over, 'frame_ticks' each."
        ),
    )
    frame_ticks: int = Field(default=2, ge=1, description="With frames='loop': ticks per frame.")
    glow: bool = Field(default=False, description="Always bright, also in the dark.")
    blend: Literal["cutout", "translucent", "additive"] = Field(
        default="translucent",
        description=(
            "'cutout': pixels are there or not; 'translucent': they mix with what is behind; "
            "'additive': they add light (magic, sparks); weak on a bright background."
        ),
    )

    @field_validator("lifetime", "speed", "spin")
    @classmethod
    def _from_to(cls, value: tuple[float, float]) -> tuple[float, float]:
        if value[0] > value[1]:
            msg = f"write the smaller number first: [{value[1]:g}, {value[0]:g}]"
            raise ValueError(msg)
        return value

    @field_validator("lifetime")
    @classmethod
    def _lives(cls, value: tuple[int, int]) -> tuple[int, int]:
        if value[0] < 1:
            msg = "a particle lives at least 1 tick"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _makes_sense(self) -> Self:
        for name in ("scale", "alpha", "tint"):
            _ordered(getattr(self, name), name)
        if any(value > 1 for _, value in self.alpha):
            msg = "'alpha' goes from 0 (not seen) to 1 (solid)"
            raise ValueError(msg)
        if (self.direction == "given") != (self.velocity is not None):
            msg = "'velocity' and direction='given' go together: [x, y, z] in blocks per tick"
            raise ValueError(msg)
        return self


class ParticleSpec(DomainModel):
    """A particle: its frames and its motion."""

    frames: tuple[tuple[LayerSpec, ...], ...] = Field(
        default=(),
        max_length=MAX_FRAMES,
        description=(
            "One list of layers per frame, in order, over compose.layers when there are any. "
            "Empty: compose.layers is the only image."
        ),
    )
    motion: ParticleMotion | None = Field(
        default=None,
        description="How they move: the preview then plays the effect. Null: only the images.",
    )
    seed: int = Field(default=0, ge=0, description="Seed of the preview: another play of it.")
