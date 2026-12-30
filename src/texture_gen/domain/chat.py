"""An image the user pasted in the chat, found on the computer (SPEC-032)."""

from datetime import datetime
from pathlib import Path

from pydantic import Field

from texture_gen.domain.base import DomainModel


class RecentImage(DomainModel):
    """An image file saved a short time ago. Only its name, size and date were read."""

    path: Path = Field(description="The file.")
    size_kb: int = Field(ge=0, description="Size in KB.")
    modified: datetime = Field(description="When it was saved.")


class ChatImage(DomainModel):
    """The image that was copied, or the recent ones to choose from."""

    path: Path | None = Field(
        default=None, description="The image, for the other tools. Null: nothing was copied."
    )
    width: int | None = Field(default=None, description="Width in pixels.")
    height: int | None = Field(default=None, description="Height in pixels.")
    recent: tuple[RecentImage, ...] = Field(
        default=(), description="Without 'path': images saved in the last day, newest first."
    )
    notes: tuple[str, ...] = Field(default=(), description="What to do next, or what is missing.")
