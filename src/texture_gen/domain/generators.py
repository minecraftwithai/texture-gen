"""Parameter models of the procedural block generators (SPEC-005).

They live in the domain because they are part of the contract Claude writes (``faces.*.params``)
and are Pydantic models; the generators themselves are in ``core.generators``.
"""

from typing import Any, Self

from pydantic import Field, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE

_MAX_CLUSTER_DIAMETER = 8


class StoneParams(DomainModel):
    """Stone-like noise: fBm plus Worley spots, mostly the middle tone."""

    ramp: int = Field(
        default=0,
        description="Palette ramp to use, by index (0 = preset; negative counts from the end).",
    )
    tones: int | None = Field(
        default=None,
        ge=2,
        le=8,
        description="Shades used, spread over the ramp. Null: min(5, ramp length).",
    )
    scale: int = Field(
        default=4,
        ge=1,
        le=16,
        description="Noise cells per side: lower = bigger blobs. Relative to the texture size.",
    )
    octaves: int = Field(default=3, ge=1, le=5, description="fBm octaves: more = finer detail.")
    roughness: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Weight of each finer octave (fBm persistence)."
    )
    spots: float = Field(
        default=0.35,
        ge=0.0,
        le=1.0,
        description="Weight of the cellular spots mixed into the noise. 0 disables them.",
    )


class OreParams(DomainModel):
    """Ore: a base texture with organic clusters in the accent ramp."""

    base: str = Field(
        default="stone",
        pattern=SNAKE_CASE,
        description=(
            "Generator for the background, e.g. 'stone'. Deepslate or netherrack looks come from "
            "the palette preset."
        ),
    )
    base_params: dict[str, Any] = Field(
        default_factory=dict, description="Parameters of the base generator."
    )
    accent_ramp: int = Field(
        default=-1, description="Palette ramp of the ore, by index (-1 = last: the accent)."
    )
    clusters: int = Field(default=4, ge=1, le=12, description="Number of ore clusters.")
    cluster_size: tuple[int, int] = Field(
        default=(2, 4),
        description=(
            "Min and max cluster diameter in pixels (1-8, for 16 px; scaled for larger sizes)."
        ),
    )
    rim: bool = Field(
        default=True,
        description="Darken the base 1 px below and right of each cluster (a drop shadow).",
    )

    @model_validator(mode="after")
    def _cluster_size_range(self) -> Self:
        low, high = self.cluster_size
        if not 1 <= low <= high <= _MAX_CLUSTER_DIAMETER:
            msg = (
                f"cluster_size must be [min, max] with 1 <= min <= max <= "
                f"{_MAX_CLUSTER_DIAMETER}, got {list(self.cluster_size)}"
            )
            raise ValueError(msg)
        return self
