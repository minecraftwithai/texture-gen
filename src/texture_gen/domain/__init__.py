"""Domain layer: Pydantic models, enums and type aliases (TextureSpec, Palette, Report, RGBAImage).

Holds no image logic and imports nothing from other project layers except `errors`.
"""

from texture_gen.domain.catalog import GeneratorInfo, PaletteInfo
from texture_gen.domain.color import Color, Palette, PaletteSpec, Ramp, RampSpec
from texture_gen.domain.export import ExportResult
from texture_gen.domain.generators import OreParams, StoneParams
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.report import Issue, Metrics, Report, TextureResult
from texture_gen.domain.spec import (
    DownscaleSpec,
    ExportSpec,
    FaceSpec,
    PostSpec,
    ReferenceSpec,
    ShapeSpec,
    TextureSpec,
)
from texture_gen.domain.types import Face, LightDirection, Mode, RGBAImage, Severity, TextureKind
from texture_gen.domain.vanilla import (
    ColorCount,
    RecolorSpec,
    VanillaDownload,
    VanillaSpec,
    VanillaTextureInfo,
    VanillaTextureList,
)

__all__ = [
    "Color",
    "ColorCount",
    "DownscaleSpec",
    "ExportResult",
    "ExportSpec",
    "Face",
    "FaceSpec",
    "GeneratorInfo",
    "Issue",
    "LightDirection",
    "Metrics",
    "Mode",
    "OreParams",
    "Palette",
    "PaletteInfo",
    "PaletteSpec",
    "PixelEdit",
    "PostSpec",
    "RGBAImage",
    "Ramp",
    "RampSpec",
    "RecolorSpec",
    "ReferenceSpec",
    "Report",
    "Severity",
    "ShapeSpec",
    "StoneParams",
    "TextureKind",
    "TextureResult",
    "TextureSpec",
    "VanillaDownload",
    "VanillaSpec",
    "VanillaTextureInfo",
    "VanillaTextureList",
]
