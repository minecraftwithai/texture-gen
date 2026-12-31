"""Which exporter each texture takes."""

from pathlib import Path

from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.types import TextureKind
from texture_gen.infra.exporter.armor import ArmorExporter
from texture_gen.infra.exporter.blocks import BlockExporter, PlantExporter
from texture_gen.infra.exporter.gui import GuiExporter
from texture_gen.infra.exporter.kinds import (
    EntityExporter,
    HeldItemExporter,
    ItemExporter,
    KindExporter,
)
from texture_gen.infra.exporter.particle import ParticleExporter


def kind_exporter(
    result: TextureResult, spec: TextureSpec, export: ExportSpec, assets: Path
) -> KindExporter:
    """The exporter for what the spec makes."""
    solid = spec.compose is not None and spec.compose.model is not None
    match spec.kind:
        case TextureKind.BLOCK:
            chosen: type[KindExporter] = PlantExporter if spec.is_plant else BlockExporter
        case TextureKind.PARTICLE:
            chosen = ParticleExporter
        case TextureKind.GUI:
            chosen = GuiExporter
        case TextureKind.ENTITY:
            chosen = EntityExporter if spec.armor is None else ArmorExporter
        case TextureKind.ITEM:
            chosen = HeldItemExporter if solid else ItemExporter
    return chosen(result, spec, export, assets)
