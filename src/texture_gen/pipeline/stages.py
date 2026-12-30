"""The pipeline stages: thin wrappers that call ``core`` with values from the context."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from texture_gen.core.color import resolve_palette
from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.core.compose import (
    colorize,
    compose,
    compose_maps,
    compose_palette,
    emissive_layer,
    resolve_references,
    vanilla_patterns,
)
from texture_gen.core.downscale import get_downscaler
from texture_gen.core.generators import run_generator
from texture_gen.core.model import resolve_model
from texture_gen.core.patch import apply_patch
from texture_gen.core.postprocess import (
    OutlineMode,
    apply_light,
    clamp_palette,
    make_seamless,
    outline,
    remove_orphans,
)
from texture_gen.core.preprocess import prepare_reference
from texture_gen.core.preview import (
    Panel,
    block_panels,
    comparison_row,
    compose_sheet,
    entity_panels,
    item_panels,
    upscale,
)
from texture_gen.core.preview.model3d import model_scale, model_views, render_model
from texture_gen.core.reference import cluster_colors, fit_display
from texture_gen.core.validation import ValidationContext, validate
from texture_gen.core.vanilla import recolor
from texture_gen.domain.color import Palette
from texture_gen.domain.compose import ComposeSpec
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.report import Issue, Report
from texture_gen.domain.spec import PostSpec, ReferenceSpec, TextureSpec
from texture_gen.domain.types import Face, Mode, RGBAImage, Severity, TextureKind
from texture_gen.domain.vanilla import VanillaSpec
from texture_gen.errors import GenerationError, SpecError
from texture_gen.pipeline.context import PipelineContext

type ImageLoader = Callable[[Path], RGBAImage]
"""Reads a reference image file (injected by the application: the pipeline does no I/O)."""
type VanillaLoader = Callable[[str, str | None], RGBAImage]
"""Reads a vanilla texture by name and Minecraft version (injected by the application)."""

_FACE_INDEX = {face: index for index, face in enumerate(Face)}
_MAIN_FACES = (Face.ALL, Face.SIDE)
_SEVERITY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def ordered_faces[T](faces: Mapping[Face, T]) -> list[Face]:
    """The faces present in ``faces``, in ``Face`` declaration order (all, top, bottom, ...)."""
    return sorted(faces, key=_FACE_INDEX.__getitem__)


def face_rng(seed: int, face: Face) -> np.random.Generator:
    """Random generator of one block face, derived from ``(seed, face)``.

    Adding or removing a face does not change the others.
    """
    return np.random.default_rng([seed, _FACE_INDEX[face]])


REFERENCE_PANEL_SIDE = 128
"""Side of the REFERENCE and RESULT panels of a guided compose preview (SPEC-019)."""


def _reference(spec: TextureSpec) -> ReferenceSpec:
    """The reference image settings: ``reference`` (mode='reference') or ``compose.reference``."""
    if spec.reference is not None:
        return spec.reference
    if spec.compose is not None and spec.compose.reference is not None:
        guide = spec.compose.reference
        return ReferenceSpec(
            path=guide.path, background=guide.background, crop=guide.crop, padding=guide.padding
        )
    msg = "mode='reference' requires 'reference' with the image path"
    raise SpecError(msg)


def entity_model(spec: TextureSpec) -> ModelSpec | None:
    """The model an entity compose spec paints on (SPEC-020/021), else ``None``.

    Raises:
        SpecError: Unknown model name (the message lists the valid ones), or a new model that
            does not fit or is not valid.
    """
    if spec.compose is None or spec.compose.model is None:
        return None
    return resolve_model(spec.compose.model)


def _compose(ctx: PipelineContext) -> ComposeSpec:
    """``spec.compose`` with its ``'ref:N'`` colors resolved from the analyzed reference."""
    spec = ctx.spec.compose
    if spec is None:
        msg = "mode='compose' requires 'compose' with materials and layers"
        raise SpecError(msg)
    return spec if ctx.guide is None else resolve_references(spec, ctx.guide.colors)


@dataclass(frozen=True)
class LoadReference:
    """Read the reference image into ``source``.

    Attributes:
        load_image: Reads an image file as RGBA.
    """

    load_image: ImageLoader
    name: str = "load_reference"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Load ``spec.reference.path``."""
        return replace(ctx, source=self.load_image(_reference(ctx.spec).path))


@dataclass(frozen=True)
class Preprocess:
    """Isolate the subject and make the reference square; items also keep its silhouette."""

    name: str = "preprocess"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Run ``prepare_reference`` with the kind rules of SPEC-003."""
        spec = ctx.spec
        kind = TextureKind.BLOCK if spec.kind is TextureKind.BLOCK else TextureKind.ITEM
        prepared = prepare_reference(ctx.require_source(), _reference(spec), kind)
        mask = prepared[..., 3] >= ALPHA_THRESHOLD if spec.kind is TextureKind.ITEM else None
        return replace(ctx, source=prepared, reference_mask=mask)


@dataclass(frozen=True)
class AnalyzeReference:
    """Split the prepared reference into numbered color groups (SPEC-019)."""

    name: str = "analyze_reference"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Cluster ``source`` into ``compose.reference.colors`` groups.

        Raises:
            SpecError: Nothing visible is left in the image.
        """
        compose_spec = ctx.spec.compose
        if compose_spec is None or compose_spec.reference is None:
            msg = "analyze_reference needs compose.reference"
            raise GenerationError(msg)
        clusters = cluster_colors(ctx.require_source(), compose_spec.reference.colors)
        if not clusters.colors:
            msg = (
                f"the reference {compose_spec.reference.path} has nothing visible after removing "
                "the background: set compose.reference.background to 'none'"
            )
            raise SpecError(msg)
        return replace(ctx, guide=clusters)


@dataclass(frozen=True)
class ResolvePalette:
    """Build the palette: preset, accents, colors extracted from the reference, outline color."""

    name: str = "resolve_palette"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Resolve ``spec.palette`` (extraction uses the prepared reference).

        In mode='compose' the palette is the materials' ramps (SPEC-018).
        """
        spec = ctx.spec
        if spec.compose is not None:
            palette = compose_palette(_compose(ctx))
        else:
            palette = resolve_palette(spec.palette, ctx.source)
        if spec.post.outline == "single" and spec.post.outline_color is not None:
            palette = Palette(ramps=(*palette.ramps, (spec.post.outline_color,)))
        return replace(ctx, palette=palette)


@dataclass(frozen=True)
class Downscale:
    """Reduce the prepared reference to the texture size (face ``all``)."""

    name: str = "downscale"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Run the downscaler named by the resolved ``downscale.method``."""
        downscaler = get_downscaler(ctx.spec.downscale.method)
        img = downscaler(ctx.require_source(), ctx.spec.size, ctx.require_palette())
        return replace(ctx, faces={Face.ALL: img})


@dataclass(frozen=True)
class Generate:
    """Run the procedural generator of every declared block face."""

    name: str = "generate"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Generate each face of ``spec.faces`` with its own rng (see :func:`face_rng`)."""
        spec, palette = ctx.spec, ctx.require_palette()
        faces = {
            face: run_generator(
                spec.faces[face].generator,
                spec.size,
                palette,
                spec.faces[face].params,
                face_rng(spec.seed, face),
            )
            for face in ordered_faces(spec.faces)
        }
        return replace(ctx, faces=faces)


def _vanilla(spec: TextureSpec) -> VanillaSpec:
    if spec.vanilla is None:
        msg = "mode='vanilla' requires 'vanilla' with the texture to recolor"
        raise SpecError(msg)
    return spec.vanilla


def no_vanilla(texture: str, version: str | None) -> RGBAImage:
    """Vanilla loader used when none is configured.

    Raises:
        SpecError: Always.
    """
    msg = (
        f"cannot read vanilla texture {texture!r}: vanilla textures are not configured in this "
        "service (it needs the user's Minecraft install)"
    )
    raise SpecError(msg)


@dataclass(frozen=True)
class LoadVanilla:
    """Read the vanilla texture (and its base) of ``spec.vanilla`` into ``source``/``base``.

    Attributes:
        load_vanilla: Reads a texture by name and Minecraft version.
    """

    load_vanilla: VanillaLoader = no_vanilla
    name: str = "load_vanilla"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Load the texture; its side must equal ``spec.size`` (entities keep any size)."""
        vanilla = _vanilla(ctx.spec)
        source = self.load_vanilla(vanilla.texture, vanilla.version)
        side = max(source.shape[:2])
        if ctx.spec.kind is not TextureKind.ENTITY and side != ctx.spec.size:
            msg = (
                f"vanilla texture {vanilla.texture!r} is {side} px: set size={side} "
                "(vanilla textures keep their size)"
            )
            raise SpecError(msg)
        base = None if vanilla.base is None else self.load_vanilla(vanilla.base, vanilla.version)
        return replace(ctx, source=source, base=base)


@dataclass(frozen=True)
class Recolor:
    """Recolor the vanilla texture with ``spec.vanilla.recolor`` (face ``all``)."""

    name: str = "recolor"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Apply the recolor rules; the drawing stays the vanilla one."""
        rules = _vanilla(ctx.spec).recolor
        return replace(ctx, faces={Face.ALL: recolor(ctx.require_source(), rules, ctx.base)})


@dataclass(frozen=True)
class Compose:
    """Paint ``spec.compose`` (SPEC-018) on a ``size × size`` canvas, once per face (SPEC-022).

    Attributes:
        load_vanilla: Reads the vanilla textures of ``'vanilla:'`` patterns.
    """

    load_vanilla: VanillaLoader = no_vanilla
    name: str = "compose"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Load the pattern textures, then compose the layers."""
        spec, compose_spec = ctx.spec, _compose(ctx)
        version = compose_spec.version
        vanilla = {
            name: self.load_vanilla(name, version) for name in vanilla_patterns(compose_spec)
        }
        model = entity_model(spec)
        if model is not None:
            material, shade = compose_maps(
                compose_spec,
                *model.atlas,
                seed=spec.seed,
                vanilla=vanilla,
                reference=ctx.guide,
                model=model,
            )
            img = colorize(compose_spec, material, shade)
            glow = emissive_layer(compose_spec, material, img)
            return replace(ctx, faces={Face.ALL: img}, emissive=glow)
        layers = compose_spec.by_face()
        faces = {}
        for face in ordered_faces(layers):
            try:
                faces[face] = compose(
                    layers[face],
                    spec.size,
                    spec.size,
                    seed=spec.seed,
                    vanilla=vanilla,
                    reference=ctx.guide,
                )
            except SpecError as exc:
                if face is Face.ALL:
                    raise
                msg = f"face '{face}': {exc}"
                raise SpecError(msg) from exc
        return replace(ctx, faces=faces)


@dataclass(frozen=True)
class RasterizeShape:
    """Draw an item from its shape (SPEC-006, not available yet)."""

    name: str = "rasterize_shape"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Always fails until SPEC-006 adds the shape rasterizer.

        Raises:
            SpecError: Always, with what to do instead.
        """
        msg = (
            "item shapes are not available yet (SPEC-006): for items use mode='reference' "
            "with a reference image"
        )
        raise SpecError(msg)


def _outline_mode(post: PostSpec) -> OutlineMode:
    match post.outline:
        case "none" | "darken_base" | "single":
            return post.outline
        case _:
            msg = "post.outline is still 'auto': run resolve_spec before the pipeline"
            raise GenerationError(msg)


@dataclass(frozen=True)
class PostProcess:
    """Give the Minecraft look (SPEC-007), in the default order.

    ``remove_orphans → outline → apply_light → make_seamless → clamp_palette``; each step
    follows the ``PostSpec`` and the flags below. Blocks with ``tiling='seamless'`` wrap around.

    Attributes:
        light: Run ``apply_light`` (off for generated blocks: generators already shade).
        seamless: Run ``make_seamless('wrap_blend')`` when the spec asks for seamless tiling.
        clamp_only: Only ``clamp_palette`` (entity atlases painted on a model: orphans and
            outlines would eat the small faces).
    """

    light: bool = True
    seamless: bool = False
    clamp_only: bool = False
    name: str = "post_process"

    def _process(self, img: RGBAImage, spec: TextureSpec, palette: Palette) -> RGBAImage:
        post = spec.post
        if self.clamp_only:
            return clamp_palette(img, palette) if post.clamp else img
        tiles = spec.kind is TextureKind.BLOCK and post.tiling == "seamless"
        if post.remove_orphans:
            img = remove_orphans(img, wrap=tiles)
        mode = _outline_mode(post)
        if mode != "none":
            img = outline(img, mode, palette, post.outline_color)
        if self.light:
            img = apply_light(img, palette, post.light_direction, wrap=tiles)
        if self.seamless and tiles:
            img = make_seamless(img, "wrap_blend", palette)
        if post.clamp:
            img = clamp_palette(img, palette)
        return img

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Post-process every face."""
        palette, faces = ctx.require_palette(), ctx.require_faces()
        processed = {face: self._process(img, ctx.spec, palette) for face, img in faces.items()}
        return replace(ctx, faces=processed)


@dataclass(frozen=True)
class ApplyEdits:
    """Apply the pixel edits of ``spec.edits`` (SPEC-022), after everything else."""

    name: str = "apply_edits"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Edit every face that has edits.

        Raises:
            SpecError: Edits for a face the texture does not have, or off the canvas.
        """
        faces = dict(ctx.require_faces())
        for face, edits in ctx.spec.edits.items():
            if face not in faces:
                known = ", ".join(f"'{name}'" for name in ordered_faces(faces))
                msg = f"edits for face '{face}': this texture has: {known}"
                raise SpecError(msg)
            faces[face] = apply_patch(faces[face], edits)
        return replace(ctx, faces=faces)


def _main_face[T](faces: Mapping[Face, T]) -> Face:
    for face in _MAIN_FACES:
        if face in faces:
            return face
    return ordered_faces(faces)[0]


def _issue_order(issue: Issue) -> tuple[int, str]:
    return _SEVERITY_ORDER[issue.severity], issue.code


def merge_reports(reports: Mapping[Face, Report], spec: TextureSpec | None) -> Report:
    """One report for every face of a texture.

    Metrics come from the main face (``all``, else ``side``, else the first); issues from every
    face, sorted by severity then code. With more than one face, each message starts with
    ``face '<face>': ``.

    Args:
        reports: Report per face (at least one).
        spec: The spec to keep in the report.

    Returns:
        The merged report.
    """
    prefix = len(reports) > 1
    issues = [
        issue.model_copy(update={"message": f"face '{face}': {issue.message}"}) if prefix else issue
        for face in ordered_faces(reports)
        for issue in reports[face].issues
    ]
    return Report(
        metrics=reports[_main_face(reports)].metrics,
        issues=tuple(sorted(issues, key=_issue_order)),
        spec=spec,
    )


@dataclass(frozen=True)
class Validate:
    """Measure every face and run the validation rules (SPEC-008)."""

    name: str = "validate"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Validate each face and merge the results (see :func:`merge_reports`)."""
        colors = None if ctx.guide is None else ctx.guide.colors
        vctx = ValidationContext.from_spec(
            ctx.spec, ctx.palette, ctx.reference_mask, colors, entity_model(ctx.spec)
        )
        reports = {face: validate(img, vctx) for face, img in ctx.require_faces().items()}
        return replace(ctx, report=merge_reports(reports, ctx.spec))


def reference_row(reference: RGBAImage, result: RGBAImage) -> list[Panel]:
    """``REFERENCE | RESULT`` at about the same size, to compare a guided texture (SPEC-019).

    For an entity painted on a model, ``result`` is its front view.
    """
    factor = max(1, REFERENCE_PANEL_SIDE // max(result.shape[:2]))
    return [
        Panel("REFERENCE", upscale(fit_display(reference, REFERENCE_PANEL_SIDE), 1)),
        Panel("RESULT", upscale(result, factor)),
    ]


@dataclass(frozen=True)
class RenderPreview:
    """Compose the preview sheet (SPEC-009): item, block or entity sheet (SPEC-017).

    In mode='vanilla' a last row shows the vanilla texture next to the result.
    """

    name: str = "render_preview"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Render the sheet with the resolved palette."""
        faces = ctx.require_faces()
        main = faces[_main_face(faces)]
        match ctx.spec.kind:
            case TextureKind.ITEM:
                rows = item_panels(main, ctx.palette)
            case TextureKind.BLOCK:
                rows = block_panels(faces, ctx.palette)
            case TextureKind.ENTITY:
                rows = entity_panels(main)
        model = entity_model(ctx.spec)
        if model is not None:
            rows.append(model_views(main, model))
        if ctx.spec.mode is Mode.VANILLA and ctx.source is not None:
            rows.append(comparison_row(ctx.source, main))
        if ctx.guide is not None and ctx.source is not None:
            result = main
            if model is not None:
                result = render_model(
                    main, model, 0.0, 0.0, model_scale(model, REFERENCE_PANEL_SIDE)
                )
            rows.append(reference_row(ctx.source, result))
        return replace(ctx, preview=compose_sheet(rows))
