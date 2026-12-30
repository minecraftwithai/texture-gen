"""Result of writing textures into a mod's assets (contract of SPEC-010)."""

from pathlib import Path

from pydantic import Field

from texture_gen.domain.base import DomainModel

MCMETA_SUFFIX = ".mcmeta"
"""Added to the whole file name of an animated texture (``lava.png.mcmeta``), as the game wants."""


class ExportResult(DomainModel):
    """Files touched by an export (or that would be, with ``dry_run``)."""

    root: Path | None = Field(default=None, description="Resources folder of the mod.")
    created: tuple[Path, ...] = Field(default=(), description="New files.")
    updated: tuple[Path, ...] = Field(default=(), description="Existing files changed.")
    skipped: tuple[Path, ...] = Field(
        default=(), description="Existing files left alone (overwrite=false)."
    )
    unchanged: tuple[Path, ...] = Field(default=(), description="Files that were already right.")
    notes: tuple[str, ...] = Field(default=(), description="What is left to do in the mod.")
