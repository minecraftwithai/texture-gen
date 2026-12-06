"""Base class shared by the domain models."""

from pydantic import BaseModel, ConfigDict


class DomainModel(BaseModel):
    """Immutable, strict Pydantic model: unknown fields are rejected, assignment raises."""

    model_config = ConfigDict(frozen=True, extra="forbid")
