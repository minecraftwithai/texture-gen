"""Entity models (SPEC-020): box UV layout and the vanilla models. Pure (NumPy only)."""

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
    "Rect",
    "VanillaModel",
    "face_rects",
    "get_model",
    "list_models",
    "model_info",
    "outside_atlas",
    "overlapping_faces",
    "part_mask",
    "sides_rect",
    "solid_mask",
    "target_rects",
    "unpainted_faces",
    "uv_mask",
]
