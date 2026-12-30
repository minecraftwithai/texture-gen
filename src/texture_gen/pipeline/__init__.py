"""Pipeline layer: `Stage` protocol, `PipelineContext`, `Pipeline` and builders.

Composes `core` algorithms into ordered stages chosen from the spec. May import only
`core`, `domain` and numpy; I/O is injected by the application.
"""

from texture_gen.pipeline.builders import build_pipeline, build_review_pipeline
from texture_gen.pipeline.context import PipelineContext, start_context
from texture_gen.pipeline.pipeline import Pipeline
from texture_gen.pipeline.resolve import DEFAULT_EXTRACT_COLORS, fitted_model, resolve_spec
from texture_gen.pipeline.stage import Stage
from texture_gen.pipeline.stages import (
    ImageLoader,
    VanillaLoader,
    merge_reports,
    ordered_faces,
    shown_model,
)

__all__ = [
    "DEFAULT_EXTRACT_COLORS",
    "ImageLoader",
    "Pipeline",
    "PipelineContext",
    "Stage",
    "VanillaLoader",
    "build_pipeline",
    "build_review_pipeline",
    "fitted_model",
    "merge_reports",
    "ordered_faces",
    "resolve_spec",
    "shown_model",
    "start_context",
]
