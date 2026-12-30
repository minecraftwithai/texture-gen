"""Animated textures (SPEC-029): drawn frames, calculated movements and the game's timing file.

The game reads the frames stacked in one PNG and their timing in ``<name>.png.mcmeta``.
"""

from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

from pydantic import Field, PositiveInt, field_validator, model_validator

from texture_gen.domain.base import Area, DomainModel
from texture_gen.domain.compose import ComposeSpec, LayerSpec
from texture_gen.domain.types import Face, RGBAImage

MAX_FRAMES = 256
LONG_ANIMATION = 64
"""More frames than this waste video memory (the longest ones of the game have about 50)."""
TICKS_PER_SECOND = 20
VANILLA_ANIMATION = "vanilla"
"""Value of ``TextureSpec.animation`` that keeps the game's own frames and timing."""


class Frame(DomainModel):
    """One drawn frame: layers over the base drawing (``compose.layers``)."""

    layers: tuple[LayerSpec, ...] = Field(
        default=(),
        description="Layers painted over compose.layers in this frame. Empty: the base drawing.",
    )
    faces: dict[Face, tuple[LayerSpec, ...]] = Field(
        default_factory=dict,
        description="With compose.faces: the layers of each face that moves, over that face.",
    )
    replace: bool = Field(
        default=False,
        description="True: draw only this frame's layers, without the base drawing below.",
    )
    time: PositiveInt | None = Field(
        default=None, description="Ticks this frame stays (20 = 1 second). Null: 'frametime'."
    )


class _Effect(DomainModel):
    """What every calculated movement has in common."""

    area: Area | None = Field(
        default=None,
        description=(
            "Only move this rectangle [x, y, width, height], e.g. the mouth of a furnace. "
            "Null: the whole texture."
        ),
    )
    faces: tuple[Face, ...] = Field(
        default=(), description="Only these faces of a block with compose.faces. Empty: every one."
    )


class Scroll(_Effect):
    """The drawing slides and comes back on the other side: lava, water, conveyor belts."""

    type: Literal["scroll"] = Field(default="scroll", description="Movement kind.")
    x: int = Field(default=0, description="Full turns to the right per cycle (negative: left).")
    y: int = Field(default=0, description="Full turns down per cycle (negative: up).")

    @model_validator(mode="after")
    def _moves(self) -> Self:
        if self.x == 0 and self.y == 0:
            msg = "scroll needs 'x' or 'y' (turns per cycle), e.g. y=1 to flow down"
            raise ValueError(msg)
        return self


class Pulse(_Effect):
    """Colors get lighter and come back: glowing runes, crystals, embers."""

    type: Literal["pulse"] = Field(default="pulse", description="Movement kind.")
    colors: tuple[str, ...] = Field(
        default=(),
        description=(
            "What glows: characters of the legend, names of materials or colors '#RRGGBB'. "
            "Empty: everything."
        ),
    )
    amount: float = Field(
        default=0.15,
        ge=-0.5,
        le=0.5,
        description="How much lighter at the peak (0.1 soft, 0.25 strong). Negative: darker.",
    )

    @field_validator("amount")
    @classmethod
    def _changes(cls, value: float) -> float:
        if value == 0:
            msg = "amount 0 changes nothing: use 0.1 (soft) to 0.25 (strong)"
            raise ValueError(msg)
        return value


class Shine(_Effect):
    """A light band crosses the drawing from the top left to the bottom right: metal, gems."""

    type: Literal["shine"] = Field(default="shine", description="Movement kind.")
    width: PositiveInt = Field(default=3, description="Width of the band in pixels.")
    amount: float = Field(default=0.2, gt=0.0, le=0.5, description="How much lighter the band is.")


class Flicker(_Effect):
    """Rows wave sideways, most at the top and nothing at the bottom: flames, smoke, plants."""

    type: Literal["flicker"] = Field(default="flicker", description="Movement kind.")
    amount: int = Field(
        default=1, ge=1, le=16, description="Most pixels the top moves to each side."
    )


Effect = Annotated[Scroll | Pulse | Shine | Flicker, Field(discriminator="type")]


class Animation(DomainModel):
    """How a texture moves: drawn frames, calculated movements, or both."""

    frames: tuple[Frame, ...] = Field(
        default=(),
        max_length=MAX_FRAMES,
        description=(
            "Drawn frames (2 or more), in order. Needs mode='compose': each one paints its layers "
            "over compose.layers, with the same legend."
        ),
    )
    effects: tuple[Effect, ...] = Field(
        default=(),
        description=(
            "Calculated movements, applied in order over the drawing (or over the drawn frames). "
            "They always close the cycle without a jump."
        ),
    )
    count: int = Field(
        default=8,
        ge=2,
        le=MAX_FRAMES,
        description="Frames made by 'effects'. Ignored with 'frames' (one per drawn frame).",
    )
    frametime: PositiveInt = Field(
        default=2, description="Ticks each frame stays (20 = 1 second; the game's lava uses 2)."
    )
    rest: int = Field(
        default=0,
        ge=0,
        description="Extra ticks on the first frame: a pause between shines or pulses.",
    )
    interpolate: bool = Field(
        default=False,
        description="The game blends each frame into the next: smooth glow with few frames.",
    )
    pingpong: bool = Field(
        default=False, description="Play the frames forward and then backward: 0 1 2 1."
    )

    @model_validator(mode="after")
    def _has_movement(self) -> Self:
        if len(self.frames) == 1:
            msg = "an animation needs 2 or more 'frames' (the first one may be empty: the base)"
            raise ValueError(msg)
        if not self.frames and not self.effects:
            msg = "set 'frames' (drawn) or 'effects' (e.g. [{'type': 'pulse'}])"
            raise ValueError(msg)
        return self

    @property
    def length(self) -> int:
        """Number of frames in the texture."""
        return len(self.frames) or self.count

    def timing(self) -> Timing:
        """Order and duration of the frames, as the game plays them."""
        times = [frame.time for frame in self.frames] or [None] * self.count
        if self.rest:
            times[0] = (times[0] or self.frametime) + self.rest
        order = list(range(self.length))
        if self.pingpong:
            order += order[-2:0:-1]
        return Timing(
            frametime=self.frametime,
            interpolate=self.interpolate,
            order=tuple((index, times[index]) for index in order),
        )


@dataclass(frozen=True)
class Timing:
    """What a ``.png.mcmeta`` file says.

    Attributes:
        frametime: Ticks of the frames without their own time.
        interpolate: Whether the game blends each frame into the next one.
        order: Frames in the order they play, each with its own ticks (``None``: ``frametime``).
    """

    frametime: int
    interpolate: bool
    order: tuple[tuple[int, int | None], ...]

    @property
    def schedule(self) -> tuple[tuple[int, int], ...]:
        """``(frame, ticks)`` in the order they play."""
        return tuple((index, time or self.frametime) for index, time in self.order)

    @classmethod
    def from_mcmeta(cls, section: dict[str, Any], count: int) -> Self:
        """Read the ``animation`` section of a file.

        Args:
            section: The parsed section.
            count: Frames in the image, played in order when the section has no list.
        """
        listed = section.get("frames") or range(count)
        order = tuple(
            (int(entry["index"]), int(entry["time"]) if "time" in entry else None)
            if isinstance(entry, dict)
            else (int(entry), None)
            for entry in listed
        )
        return cls(int(section.get("frametime", 1)), bool(section.get("interpolate", False)), order)

    def to_mcmeta(self, count: int) -> dict[str, Any]:
        """The file's content, without what the game assumes by itself.

        Args:
            count: Frames in the image.
        """
        section: dict[str, Any] = {"frametime": self.frametime}
        if self.interpolate:
            section["interpolate"] = True
        if self.order != tuple((index, None) for index in range(count)):
            section["frames"] = [
                index if time is None else {"index": index, "time": time}
                for index, time in self.order
            ]
        return {"animation": section}


@dataclass(frozen=True, eq=False)
class Strip:
    """An animated texture of the game: its frames and their timing."""

    frames: tuple[RGBAImage, ...]
    timing: Timing


def frame_compose(compose: ComposeSpec, frame: Frame) -> ComposeSpec:
    """The drawing of one frame, as a compose spec on its own.

    Raises:
        ValueError: The frame does not match the base drawing (the message says what to change).
    """
    if compose.faces:
        if frame.layers:
            msg = "the block has compose.faces: put the frame's layers in 'faces' too"
            raise ValueError(msg)
        unknown = [f"'{face}'" for face in frame.faces if face not in compose.faces]
        if unknown:
            names = ", ".join(f"'{face}'" for face in compose.faces)
            msg = f"face {', '.join(unknown)} is not in compose.faces ({names}): add it there too"
            raise ValueError(msg)
    elif frame.faces:
        msg = "'faces' needs compose.faces; use 'layers' for a texture with one drawing"
        raise ValueError(msg)

    def over(base: tuple[LayerSpec, ...], own: tuple[LayerSpec, ...]) -> tuple[LayerSpec, ...]:
        return own if frame.replace and own else (*base, *own)

    fields: dict[str, Any] = {name: getattr(compose, name) for name in ComposeSpec.model_fields}
    fields["layers"] = over(compose.layers, frame.layers)
    fields["faces"] = {
        face: over(layers, frame.faces.get(face, ())) for face, layers in compose.faces.items()
    }
    return ComposeSpec(**fields)
