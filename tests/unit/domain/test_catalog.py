"""Catalog and export models served to the adapters (SPEC-011)."""

from pathlib import Path

from texture_gen.domain.catalog import PaletteInfo
from texture_gen.domain.color import Color
from texture_gen.domain.export import ExportResult


def test_palette_info_keeps_ramps() -> None:
    info = PaletteInfo(name="vanilla_stone", ramps=((Color("#101010"), Color("#808080")),))
    assert info.ramps[0][1].to_hex() == "#808080"


def test_export_result_defaults_to_empty_lists() -> None:
    result = ExportResult(created=(Path("a.png"),))
    assert result.created == (Path("a.png"),)
    assert result.updated == ()
    assert result.skipped == ()
