"""Entity models (SPEC-020): box UV layout and the vanilla models. Pure (NumPy only)."""

from texture_gen.core.model.bbmodel import to_bbmodel
from texture_gen.core.model.pack import (
    ATLAS_SIZES,
    MAX_CUBES,
    check_model,
    footprint,
    pack_uvs,
    resolve_model,
)
from texture_gen.core.model.uv import (
    Rect,
    face_rects,
    outside_atlas,
    overlapping_faces,
    part_mask,
    sides_rect,
    solid_mask,
    target_rects,
    unpainted_faces,
    uv_mask,
)
from texture_gen.core.model.vanilla import VanillaModel, get_model, list_models, model_info

__all__ = [
    "ATLAS_SIZES",
    "MAX_CUBES",
    "Rect",
    "VanillaModel",
    "check_model",
    "face_rects",
    "footprint",
    "get_model",
    "list_models",
    "model_info",
    "outside_atlas",
    "overlapping_faces",
    "pack_uvs",
    "part_mask",
    "resolve_model",
    "sides_rect",
    "solid_mask",
    "target_rects",
    "to_bbmodel",
    "unpainted_faces",
    "uv_mask",
]
