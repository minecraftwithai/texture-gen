"""Base class shared by the domain models."""

from pydantic import BaseModel, ConfigDict, NonNegativeInt, PositiveInt

Area = tuple[NonNegativeInt, NonNegativeInt, PositiveInt, PositiveInt]
"""A rectangle ``(x, y, width, height)`` in texture pixels. A plain alias, not ``type``: it stays
inline in the JSON Schema instead of becoming a ``$defs`` entry without a description."""


class DomainModel(BaseModel):
    """Immutable, strict Pydantic model: unknown fields are rejected, assignment raises."""

    model_config = ConfigDict(frozen=True, extra="forbid")
