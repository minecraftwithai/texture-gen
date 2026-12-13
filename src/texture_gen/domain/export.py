"""Result of writing textures into a mod's assets (contract of SPEC-010)."""

from pathlib import Path

from pydantic import Field

from texture_gen.domain.base import DomainModel


class ExportResult(DomainModel):
    """Files touched by an export (or that would be, with ``dry_run``)."""

    created: tuple[Path, ...] = Field(default=(), description="New files.")
    updated: tuple[Path, ...] = Field(default=(), description="Existing files changed.")
    skipped: tuple[Path, ...] = Field(
        default=(), description="Existing files left alone (overwrite=false)."
    )
