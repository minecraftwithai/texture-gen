"""Builds the right pipeline for a spec (Builder): one stage list per (mode, kind)."""

from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Mode, TextureKind
from texture_gen.pipeline.pipeline import Pipeline
from texture_gen.pipeline.stage import Stage
from texture_gen.pipeline.stages import (
    AnalyzeReference,
    ApplyEdits,
    Compose,
    Downscale,
    Generate,
    ImageLoader,
    LoadReference,
    LoadVanilla,
    PostProcess,
    Preprocess,
    RasterizeShape,
    Recolor,
    RenderPreview,
    ResolvePalette,
    Validate,
    VanillaLoader,
    no_vanilla,
)


def _review() -> tuple[Stage, ...]:
    return Validate(), RenderPreview()


def _finish(spec: TextureSpec) -> tuple[Stage, ...]:
    """The last stages of a new texture: its saved pixel edits, if any, then the review."""
    return (ApplyEdits(), *_review()) if spec.edits else _review()


def _palette(spec: TextureSpec, load_image: ImageLoader) -> tuple[Stage, ...]:
    if spec.mode is Mode.REFERENCE:
        return LoadReference(load_image), Preprocess(), ResolvePalette()
    if spec.compose is not None and spec.compose.reference is not None:
        return LoadReference(load_image), Preprocess(), AnalyzeReference(), ResolvePalette()
    return (ResolvePalette(),)


def build_pipeline(
    spec: TextureSpec, *, load_image: ImageLoader, load_vanilla: VanillaLoader = no_vanilla
) -> Pipeline:
    """The pipeline that makes the texture of ``spec``.

    - reference+item: load → preprocess → palette → downscale → post → validate → preview
    - reference+block: same, and post makes it seamless
    - describe+block: palette → generate (per face) → post (orphans, clamp) → validate → preview
    - describe+item: palette → rasterize shape → post → validate → preview
    - vanilla (item or block): load vanilla → recolor → validate → preview (no palette, no post)
    - compose (item or block): [load reference → preprocess → analyze, with compose.reference]
      → palette (material ramps) → compose → post (no extra light) → validate → preview
    - compose+entity: the same on the model's atlas (SPEC-020), post only clamps; the preview
      adds the model in 3D

    With ``spec.edits``, the pixel edits are applied right before validate (SPEC-022).

    Args:
        spec: The resolved spec (see :func:`resolve_spec`).
        load_image: Reads the reference image (I/O stays in the application).
        load_vanilla: Reads vanilla textures (mode='vanilla').

    Returns:
        The pipeline; run it on :func:`start_context`.
    """
    if spec.mode is Mode.VANILLA:
        return Pipeline((LoadVanilla(load_vanilla), Recolor(), *_finish(spec)))
    if spec.mode is Mode.COMPOSE:
        post = (
            PostProcess(clamp_only=True)
            if spec.kind is TextureKind.ENTITY
            else PostProcess(light=False, seamless=True)
        )
        made = (Compose(load_vanilla), post)
        return Pipeline((*_palette(spec, load_image), *made, *_finish(spec)))
    make: tuple[Stage, ...]
    match spec.mode, spec.kind:
        case Mode.REFERENCE, TextureKind.ITEM:
            make = (Downscale(), PostProcess())
        case Mode.REFERENCE, TextureKind.BLOCK:
            make = (Downscale(), PostProcess(seamless=True))
        case Mode.DESCRIBE, TextureKind.BLOCK:
            make = (Generate(), PostProcess(light=False))
        case _:
            make = (RasterizeShape(), PostProcess())
    return Pipeline((*_palette(spec, load_image), *make, *_finish(spec)))


def build_review_pipeline(
    spec: TextureSpec, *, load_image: ImageLoader, load_vanilla: VanillaLoader = no_vanilla
) -> Pipeline:
    """Re-check faces that already exist (after a patch): palette → validate → preview.

    In mode='vanilla' the palette step becomes loading the vanilla texture (for the
    before/after row).

    Args:
        spec: The resolved spec of the texture.
        load_image: Reads the reference image, when the palette is extracted from it.
        load_vanilla: Reads vanilla textures (mode='vanilla').

    Returns:
        The pipeline; run it on a context whose ``faces`` are set.
    """
    if spec.mode is Mode.VANILLA:
        return Pipeline((LoadVanilla(load_vanilla), *_review()))
    return Pipeline((*_palette(spec, load_image), *_review()))
