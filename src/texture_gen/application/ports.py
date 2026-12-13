"""Ports the application depends on, implemented elsewhere (Exporter: SPEC-010)."""

from typing import Protocol

from texture_gen.domain.export import ExportResult
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec


class Exporter(Protocol):
    """Writes a generated texture into a mod's ``assets/`` folder."""

    def export(self, result: TextureResult, export: ExportSpec) -> ExportResult:
        """Write the textures (and models, blockstate, lang) of ``result``.

        Args:
            result: What ``TextureService.generate`` produced.
            export: Mod id, resources root and overwrite/dry-run flags.

        Returns:
            The files created, updated and skipped.
        """
        ...
