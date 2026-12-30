"""Blocks that are more than a cube: with a model, with states, plants (SPEC-037, SPEC-038)."""

import re
from itertools import product
from typing import Annotated, Literal, Self

from pydantic import Field, NonNegativeInt, field_validator, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.compose import LayerSpec, ModelName
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.types import Face

_PAIR = r"[a-z0-9_]+=[a-z0-9_]+"
_STATE = re.compile(rf"{_PAIR}(,{_PAIR})*")
_TAKEN = ("facing", "axis", "half")
"""Properties the placement and tall plants already use."""
_FILES = frozenset({*Face, "particle", "upper", "horizontal", "emissive", "preview"})
"""Endings that already mean something in the name of a file."""
AGE = "age"
HALF = "half"
PlantShape = Literal["cross", "crop", "flat", "wall"]
Layers = tuple[LayerSpec, ...]


class BlockLook(DomainModel):
    """How a block looks in one of its states."""

    model: ModelName | ModelSpec | None = Field(
        default=None,
        description=(
            "Another model for this state; 'layers' then paint it from the start. Null: the "
            "model (or cube) of 'compose'."
        ),
    )
    layers: Layers = Field(
        default=(), description="Layers over the main drawing. Nothing at all: the main drawing."
    )
    faces: dict[Face, Layers] = Field(
        default_factory=dict,
        description="With compose.faces: the layers over each face that changes.",
    )

    @model_validator(mode="after")
    def _a_model_is_painted(self) -> Self:
        if self.model is not None and (self.faces or not self.layers):
            msg = "a state with its own 'model' needs 'layers' that paint it (and no 'faces')"
            raise ValueError(msg)
        return self

    @property
    def is_main(self) -> bool:
        """Whether it is the main drawing, unchanged."""
        return self.model is None and not self.layers and not any(self.faces.values())


class Stage(DomainModel):
    """One stage of a plant that grows."""

    layers: Layers = Field(
        default=(), description="Its drawing, over compose.layers when there are any."
    )
    upper: Layers = Field(default=(), description="Its upper half, for a plant 2 blocks tall.")


def state_pairs(state: str) -> dict[str, str]:
    """``'lit=true,level=2'`` as a dictionary."""
    return dict(pair.split("=") for pair in state.split(",") if pair)


def state_file(state: str) -> str:
    """The ending of a state's files: ``lit=true`` → ``lit``, ``level=2`` → ``level_2``."""
    return "_".join(
        name if value == "true" else f"{name}_{value}" for name, value in state_pairs(state).items()
    )


class BlockSpec(DomainModel):
    """What a block has besides its main drawing: states, placement, growth."""

    placement: Literal["auto", "simple", "facing", "axis"] = Field(
        default="auto",
        description=(
            "'facing': its front (north, -z) turns to the player; 'axis': lies on its side like a "
            "log; 'simple': always the same. 'auto': 'facing' with a front face or on a wall."
        ),
    )
    states: dict[str, BlockLook] = Field(
        default_factory=dict,
        description=(
            "Looks that are not the main drawing, by property: {'lit=true': {'layers': [...]}, "
            "'broken=true,lit=true': {...}}. The rest shows the main drawing. A property with "
            "words needs all of them: {'mood=calm': {}, 'mood=angry': {...}}."
        ),
    )
    render: Literal["auto", "solid", "cutout", "translucent"] = Field(
        default="auto",
        description=(
            "How the game draws its empty pixels. 'auto': 'cutout' with empty pixels, "
            "'translucent' with see-through ones, else 'solid'."
        ),
    )
    shape: PlantShape | None = Field(
        default=None,
        description=(
            "Plants, drawn like an item, with empty pixels around: 'cross' (flowers, saplings, "
            "mushrooms), 'crop' (wheat), 'flat' (lies on the ground or water), 'wall' (hangs on a "
            "wall). Null: a cube, or compose.model."
        ),
    )
    upper: Layers = Field(
        default=(), description="Plants 2 blocks tall: the upper half; 'compose' is the lower one."
    )
    stages: tuple[Stage, ...] = Field(
        default=(), description="Plants that grow: a drawing for each stage, the ripe one last."
    )
    ages: tuple[NonNegativeInt, ...] | None = Field(
        default=None,
        description=(
            "The age each stage starts at, e.g. [0, 2, 4, 7] for 4 drawings and 8 ages. Null: "
            "one age per stage."
        ),
    )
    potted: bool = Field(default=False, description="Also the plant in a flower pot ('cross').")
    icon: Annotated[str, Field(pattern=SNAKE_CASE)] | None = Field(
        default=None,
        description=(
            "Item texture shown in the inventory and in the hand (seeds, a fruit). Null: the "
            "plant itself, or the block in 3D."
        ),
    )

    @field_validator("states")
    @classmethod
    def _states_are_properties(cls, value: dict[str, BlockLook]) -> dict[str, BlockLook]:
        seen: dict[str, str] = {}
        for state in value:
            if _STATE.fullmatch(state) is None:
                msg = f"state {state!r}: write 'property=value' in a-z, 0-9 and _, e.g. 'lit=true'"
                raise ValueError(msg)
            pairs = state_pairs(state)
            if len(pairs) != state.count("="):
                msg = f"state {state!r} has the same property twice"
                raise ValueError(msg)
            taken = [name for name in pairs if name in _TAKEN]
            if taken:
                msg = f"state {state!r}: {taken[0]!r} is written by 'placement' and tall plants"
                raise ValueError(msg)
            ending = state_file(state)
            if ending in _FILES or ending in seen:
                other = f"state {seen[ending]!r}" if ending in seen else "another file"
                msg = f"state {state!r} would have the file name of {other}: rename the property"
                raise ValueError(msg)
            seen[ending] = state
        return value

    @model_validator(mode="after")
    def _words_have_an_opposite(self) -> Self:
        for name, values in self.properties().items():
            if len(values) == 1:
                only = f"{name}={values[0]}"
                msg = f"property {name!r} has only {only!r}: add the others, {{}} for the main one"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _plants(self) -> Self:
        if self.shape is None:
            used = [n for n in ("upper", "stages", "ages", "potted") if getattr(self, n)]
            if used:
                msg = f"'{used[0]}' is for plants: set 'shape' too, e.g. 'cross'"
                raise ValueError(msg)
            return self
        if self.potted and self.shape != "cross":
            msg = "'potted' is only for shape='cross'"
            raise ValueError(msg)
        if self.states and (self.stages or self.upper):
            msg = "'states' does not go with 'stages' or 'upper': use one of them"
            raise ValueError(msg)
        if self.stages and self.upper:
            msg = "with 'stages', each stage has its own 'upper'"
            raise ValueError(msg)
        if self.is_tall and self.shape not in ("cross", "crop"):
            msg = "'upper' is only for shape='cross' or 'crop'"
            raise ValueError(msg)
        if any(look.model is not None for look in self.states.values()):
            msg = "a plant with 'shape' has no 'model' in its states"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _ages_match_the_stages(self) -> Self:
        if self.ages is None:
            return self
        rising = all(a < b for a, b in zip(self.ages, self.ages[1:], strict=False))
        if len(self.ages) != len(self.stages) or self.ages[:1] != (0,) or not rising:
            msg = (
                f"'ages' needs one number per stage ({len(self.stages)}), starting at 0 and "
                "growing, e.g. [0, 2, 4, 7]"
            )
            raise ValueError(msg)
        return self

    @property
    def is_tall(self) -> bool:
        """Whether the plant takes 2 blocks."""
        return bool(self.upper) or any(stage.upper for stage in self.stages)

    def properties(self) -> dict[str, tuple[str, ...]]:
        """Every value of the properties in ``states``, the ones nobody wrote included."""
        written: dict[str, list[str]] = {}
        for state in self.states:
            for name, value in state_pairs(state).items():
                own = written.setdefault(name, [])
                own += [] if value in own else [value]
        out: dict[str, tuple[str, ...]] = {}
        for name, values in written.items():
            if set(values) <= {"true", "false"}:
                out[name] = ("false", "true")
            elif all(value.isdecimal() for value in values):
                out[name] = tuple(str(n) for n in range(max(map(int, values)) + 1))
            else:
                out[name] = tuple(values)
        return out

    def combinations(self) -> list[tuple[dict[str, str], str | None]]:
        """Every combination of the properties, and the state it shows (``None``: the main one).

        When several states fit, the one that says more wins, then the first.
        """
        known = self.properties()
        out: list[tuple[dict[str, str], str | None]] = []
        for values in product(*known.values()):
            own = dict(zip(known, values, strict=True))
            fitting = [s for s in self.states if state_pairs(s).items() <= own.items()]
            best = max(fitting, key=lambda s: len(state_pairs(s)), default=None)
            shows_main = best is None or self.states[best].is_main
            out.append((own, None if shows_main else best))
        return out

    def growth(self) -> list[int]:
        """The stage of every age."""
        starts = self.ages or tuple(range(len(self.stages)))
        if not starts:
            return []
        return [max(i for i, at in enumerate(starts) if at <= age) for age in range(starts[-1] + 1)]
