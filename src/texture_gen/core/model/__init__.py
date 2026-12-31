"""Entity models (SPEC-020): box UV layout and the vanilla models. Pure (NumPy only)."""

from texture_gen.core.model.angles import FAR, Fitted, fit_angles
from texture_gen.core.model.armor import GECKOLIB_BONES, high_rows, with_armor
from texture_gen.core.model.bbmodel import to_bbmodel, with_texture
from texture_gen.core.model.block_json import (
    block_model,
    check_block,
    overhang,
    particle_texture,
    seen_alpha,
)
from texture_gen.core.model.crop import crop_parts
from texture_gen.core.model.geometry import euler_matrix, matrix_euler, part_corners
from texture_gen.core.model.importer import ImportedModel, parse_bbmodel
from texture_gen.core.model.item_json import HeldShape, display_matrix, hold_model, item_model
from texture_gen.core.model.link import expand_parts, posed
from texture_gen.core.model.pack import (
    ATLAS_SIZES,
    MAX_CUBES,
    check_model,
    footprint,
    pack_uvs,
    resolve_model,
)
from texture_gen.core.model.plant import plant_model
from texture_gen.core.model.uv import (
    Rect,
    face_rects,
    face_uv,
    outside_atlas,
    overlapping_faces,
    part_mask,
    sides_rect,
    solid_mask,
    target_rects,
    unpainted_faces,
    uv_mask,
)
from texture_gen.core.model.vanilla import (
    VanillaModel,
    describe_model,
    get_model,
    list_models,
    model_info,
)

__all__ = [
    "ATLAS_SIZES",
    "FAR",
    "GECKOLIB_BONES",
    "MAX_CUBES",
    "Fitted",
    "HeldShape",
    "ImportedModel",
    "Rect",
    "VanillaModel",
    "block_model",
    "check_block",
    "check_model",
    "crop_parts",
    "describe_model",
    "display_matrix",
    "euler_matrix",
    "expand_parts",
    "face_rects",
    "face_uv",
    "fit_angles",
    "footprint",
    "get_model",
    "high_rows",
    "hold_model",
    "item_model",
    "list_models",
    "matrix_euler",
    "model_info",
    "outside_atlas",
    "overhang",
    "overlapping_faces",
    "pack_uvs",
    "parse_bbmodel",
    "part_corners",
    "part_mask",
    "particle_texture",
    "plant_model",
    "posed",
    "resolve_model",
    "seen_alpha",
    "sides_rect",
    "solid_mask",
    "target_rects",
    "to_bbmodel",
    "unpainted_faces",
    "uv_mask",
    "with_armor",
    "with_texture",
]
