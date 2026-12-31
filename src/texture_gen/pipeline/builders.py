"""Builds the right pipeline for a spec (Builder): one stage list per (mode, kind)."""

from texture_gen.domain.animation import Animation
from texture_gen.domain.sketch import main_sketch, sketches
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Mode, TextureKind
from texture_gen.pipeline.gui_view import JoinPieces
from texture_gen.pipeline.particle_view import PlayMotion
from texture_gen.pipeline.pipeline import Pipeline
from texture_gen.pipeline.stage import Stage
from texture_gen.pipeline.stages import (
    AnalyzeReference,
    Animate,
    AnimationLoader,
    ApplyEdits,
    Compose,
    Downscale,
    DrawSketches,
    ImageLoader,
    LoadComparison,
    LoadReference,
    LoadVanilla,
    PostProcess,
    Preprocess,
    Recolor,
    RenderPreview,
    ResolvePalette,
    Validate,
    VanillaLoader,
    no_animation,
    no_vanilla,
)


def _review(spec: TextureSpec, load_vanilla: VanillaLoader) -> tuple[Stage, ...]:
    play = (PlayMotion(),) if spec.particle is not None else ()
    compare = (LoadComparison(load_vanilla),) if spec.compare_with is not None else ()
    return (*play, Validate(), *compare, RenderPreview())


def _made(spec: TextureSpec, *stages: Stage) -> tuple[Stage, ...]:
    """The stages that draw, then the saved pixel edits, if any; once per frame if animated."""
    make = (*stages, ApplyEdits()) if spec.edits else stages
    if isinstance(spec.animation, Animation):
        make = (Animate(make),)
    if spec.gui is not None:
        make = (DrawSketches(stages), JoinPieces())
        return (*make, ApplyEdits()) if spec.edits else make
    if main_sketch(spec) is not None:
        return (DrawSketches(stages), ApplyEdits()) if spec.edits else (DrawSketches(stages),)
    return (*make, DrawSketches(stages)) if sketches(spec) else make


def _palette(spec: TextureSpec, load_image: ImageLoader) -> tuple[Stage, ...]:
    if spec.mode is Mode.REFERENCE:
        return LoadReference(load_image), Preprocess(), ResolvePalette()
    if spec.compose is not None and spec.compose.reference is not None:
        return LoadReference(load_image), Preprocess(), AnalyzeReference(), ResolvePalette()
    return (ResolvePalette(),)


def build_pipeline(
    spec: TextureSpec,
    *,
    load_image: ImageLoader,
    load_vanilla: VanillaLoader = no_vanilla,
    load_animation: AnimationLoader = no_animation,
) -> Pipeline:
    """The pipeline that makes the texture of ``spec``.

    - reference+item: load → preprocess → palette → downscale → post → validate → preview
    - reference+block: same, and post makes it seamless
    - vanilla (item or block): load vanilla → recolor → validate → preview (no palette, no post)
    - compose (item or block): [load reference → preprocess → analyze, with compose.reference]
      → palette (material ramps) → compose → post (no extra light) → validate → preview
    - compose on a model (entity or 3D item): the same on the model's atlas (SPEC-020), post
      only clamps; the preview adds the model in 3D

    With ``spec.edits``, the pixel edits are applied right before validate (SPEC-022). With
    ``spec.animation``, the stages that draw become a single ``animate`` stage (SPEC-029).

    Args:
        spec: The resolved spec (see :func:`resolve_spec`).
        load_image: Reads the reference image (I/O stays in the application).
        load_vanilla: Reads vanilla textures (mode='vanilla' and ``compare_with``).
        load_animation: Reads the frames of the vanilla textures the game animates.

    Returns:
        The pipeline; run it on :func:`start_context`.
    """
    review = _review(spec, load_vanilla)
    if spec.mode is Mode.VANILLA:
        load = LoadVanilla(load_vanilla, load_animation)
        return Pipeline((load, *_made(spec, Recolor()), *review))
    if spec.mode is Mode.COMPOSE:
        post = (
            PostProcess(clamp_only=True)
            if spec.compose is not None and spec.compose.model is not None
            else PostProcess(light=False, seamless=True)
        )
        made = _made(spec, Compose(load_vanilla), post)
        return Pipeline((*_palette(spec, load_image), *made, *review))
    made = _made(spec, Downscale(), PostProcess(seamless=spec.kind is TextureKind.BLOCK))
    return Pipeline((*_palette(spec, load_image), *made, *review))


def build_review_pipeline(
    spec: TextureSpec, *, load_image: ImageLoader, load_vanilla: VanillaLoader = no_vanilla
) -> Pipeline:
    """Re-check faces that already exist (after a patch): palette → validate → preview.

    In mode='vanilla' the palette step becomes loading the vanilla texture (for the
    before/after row).

    Args:
        spec: The resolved spec of the texture.
        load_image: Reads the reference image, when the palette is extracted from it.
        load_vanilla: Reads vanilla textures (mode='vanilla' and ``compare_with``).

    Returns:
        The pipeline; run it on a context whose ``faces`` are set.
    """
    if spec.mode is Mode.VANILLA:
        return Pipeline((LoadVanilla(load_vanilla), *_review(spec, load_vanilla)))
    return Pipeline((*_palette(spec, load_image), *_review(spec, load_vanilla)))
