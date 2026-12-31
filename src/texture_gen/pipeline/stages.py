"""The pipeline stages: thin wrappers that call ``core`` with values from the context."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from texture_gen.core.animation import (
    RGB,
    animation_issues,
    apply_effects,
    is_still,
    merge_frame_reports,
    pulse_mask,
    still_issue,
)
from texture_gen.core.color import resolve_palette
from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.core.compose import (
    colorize,
    compose,
    compose_maps,
    compose_palette,
    emissive_layer,
    paint_tones,
    resolve_references,
    vanilla_patterns,
)
from texture_gen.core.downscale import get_downscaler
from texture_gen.core.model import FAR, Fitted, hold_model, resolve_model
from texture_gen.core.patch import apply_patch
from texture_gen.core.postprocess import (
    OutlineMode,
    apply_light,
    clamp_palette,
    make_seamless,
    outline,
    remove_orphans,
    solid,
    with_alpha_of,
)
from texture_gen.core.preprocess import prepare_reference
from texture_gen.core.preview import (
    Panel,
    block_panels,
    comparison_row,
    compose_sheet,
    entity_panels,
    frames_row,
    game_row,
    item_panels,
    upscale,
    zoom_to,
)
from texture_gen.core.preview.held import held_model_row, held_row
from texture_gen.core.preview.model3d import model_scale, model_views, render_model
from texture_gen.core.reference import cluster_colors, fit_display
from texture_gen.core.validation import ValidationContext, validate
from texture_gen.core.vanilla import recolor
from texture_gen.domain.animation import Animation, Frame, Pulse, Strip, frame_compose
from texture_gen.domain.color import Palette
from texture_gen.domain.compose import ComposeSpec
from texture_gen.domain.hand import HeldModel
from texture_gen.domain.model import ModelSpec, Vec3
from texture_gen.domain.report import Issue, Report
from texture_gen.domain.sketch import Sketch, main_sketch, sketches
from texture_gen.domain.spec import PostSpec, ReferenceSpec, TextureSpec
from texture_gen.domain.types import Face, Mode, RGBAImage, Severity, TextureKind
from texture_gen.domain.vanilla import VanillaSpec
from texture_gen.errors import GenerationError, SpecError
from texture_gen.pipeline.armor_view import armor_issues, armor_rows
from texture_gen.pipeline.block_view import block_issues, block_rows
from texture_gen.pipeline.context import PipelineContext
from texture_gen.pipeline.gui_view import gui_issues, gui_rows
from texture_gen.pipeline.particle_view import particle_issues, particle_rows
from texture_gen.pipeline.resolve import fitted_model
from texture_gen.pipeline.stage import Stage

type ImageLoader = Callable[[Path], RGBAImage]
"""Reads a reference image file (injected by the application: the pipeline does no I/O)."""
type VanillaLoader = Callable[[str, str | None], RGBAImage]
"""Reads a vanilla texture by name and Minecraft version (injected by the application)."""
type AnimationLoader = Callable[[str, str | None], Strip | None]
"""Reads the frames of a vanilla texture, if the game animates it (injected as well)."""

_FACE_INDEX = {face: index for index, face in enumerate(Face)}
_MAIN_FACES = (Face.ALL, Face.SIDE)
_SEVERITY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def ordered_faces[T](faces: Mapping[Face, T]) -> list[Face]:
    """The faces present in ``faces``, in ``Face`` declaration order (all, top, bottom, ...)."""
    return sorted(faces, key=_FACE_INDEX.__getitem__)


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


def painted_model(spec: TextureSpec) -> ModelSpec | None:
    """The model a compose spec paints on: a mob or a 3D item (SPEC-020, 031), else ``None``.

    Raises:
        SpecError: Unknown model name (the message lists the valid ones), or a new model that
            does not fit or is not valid.
    """
    if spec.compose is None or spec.compose.model is None:
        return None
    return resolve_model(spec.compose.model)


def shown_model(spec: TextureSpec) -> tuple[ModelSpec | None, tuple[Fitted, ...]]:
    """The painted model as the game will show it (see :func:`fitted_model`)."""
    model = painted_model(spec)
    return (None, ()) if model is None else fitted_model(spec, model)


def _angles(turn: Vec3) -> str:
    return f"[{', '.join(f'{angle:g}' for angle in turn)}]"


def angle_issue(changed: Sequence[Fitted]) -> Issue:
    """Says which parts could not be turned as asked."""
    listed = ", ".join(f"{one.part} {_angles(one.asked)} -> {_angles(one.got)}" for one in changed)
    hint = "Use -45, -22.5, 22.5 or 45 around one axis, on top of quarter turns"
    if any(one.off > FAR for one in changed):
        hint += "; or make the part of straight boxes, or animate it with GeckoLib (free angles)"
    return Issue(
        severity=Severity.WARNING,
        code="ANGLE_LIMITED",
        message=f"this Minecraft turns boxes by a few angles only; moved to the nearest: {listed}",
        hint=hint,
    )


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


def no_animation(texture: str, version: str | None) -> Strip | None:
    """Animation loader used when none is configured: every texture is still."""
    return None


@dataclass(frozen=True)
class LoadVanilla:
    """Read the vanilla texture (and its base) of ``spec.vanilla`` into ``source``/``base``.

    With ``animation='vanilla'`` its frames and timing go to ``frames``/``timing`` (SPEC-029).

    Attributes:
        load_vanilla: Reads a texture by name and Minecraft version.
        load_animation: Reads the frames of a texture the game animates.
    """

    load_vanilla: VanillaLoader = no_vanilla
    load_animation: AnimationLoader = no_animation
    name: str = "load_vanilla"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Load the texture; its side must equal ``spec.size`` (mobs and screens: any)."""
        vanilla = _vanilla(ctx.spec)
        source = self.load_vanilla(vanilla.texture, vanilla.version)
        side = max(source.shape[:2])
        free = ctx.spec.kind in (TextureKind.ENTITY, TextureKind.GUI)
        if not free and side != ctx.spec.size:
            msg = (
                f"vanilla texture {vanilla.texture!r} is {side} px: set size={side} "
                "(vanilla textures keep their size)"
            )
            raise SpecError(msg)
        base = None if vanilla.base is None else self.load_vanilla(vanilla.base, vanilla.version)
        ctx = replace(ctx, source=source, base=base)
        strip = self.load_animation(vanilla.texture, vanilla.version)
        if strip is not None:
            ctx = replace(ctx, vanilla_frames=len(strip.frames))
        if ctx.spec.animation != "vanilla":
            return ctx
        if strip is None:
            msg = (
                f"the game does not animate {vanilla.texture!r}: use an object with 'effects' in "
                "'animation', or a texture with frames (block/lava_still, block/sea_lantern)"
            )
            raise SpecError(msg)
        return replace(ctx, frames={Face.ALL: strip.frames}, timing=strip.timing)


@dataclass(frozen=True)
class Recolor:
    """Recolor the vanilla texture with ``spec.vanilla.recolor`` (face ``all``)."""

    name: str = "recolor"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Apply the recolor rules; the drawing stays the vanilla one."""
        rules = _vanilla(ctx.spec).recolor
        if ctx.frames:
            moved = tuple(recolor(np.stack(ctx.frames[Face.ALL]), rules, ctx.base))
            return replace(ctx, faces={Face.ALL: moved[0]}, frames={Face.ALL: moved})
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
        model = painted_model(spec)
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
        height, width = ctx.canvas or (spec.size, spec.size)
        faces = {}
        for face in ordered_faces(layers):
            try:
                faces[face] = compose(
                    layers[face],
                    height,
                    width,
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
class DrawSketches:
    """Make the other drawings of the texture: states, stages, halves (SPEC-037, SPEC-038).

    Pixel edits of the main drawing show in the ones that go over it, where they did not paint.
    When the spec has no main drawing, one of them takes its place.

    Attributes:
        make: The stages that draw a texture, the same ones the main drawing uses.
    """

    make: tuple[Stage, ...]
    name: str = "draw_sketches"

    def _draw(
        self, ctx: PipelineContext, compose_spec: ComposeSpec, size: tuple[int, int] | None
    ) -> Mapping[Face, RGBAImage]:
        spec = ctx.spec.model_copy(update={"compose": compose_spec})
        made = replace(ctx, spec=spec, canvas=size, faces={})
        for stage in self.make:
            made = stage(made)
        return made.require_faces()

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Draw each one.

        Raises:
            SpecError: A drawing does not fit; the message says which.
        """
        spec = ctx.spec
        plain = self._draw(ctx, _compose(ctx), None) if spec.edits and ctx.faces else {}
        extras = {}
        for sketch in sketches(spec):
            try:
                faces = dict(self._draw(ctx, sketch.compose, sketch.size))
            except SpecError as exc:
                msg = f"{sketch.where}: {exc}"
                raise SpecError(msg) from exc
            if sketch.over:
                for face, before in plain.items():
                    same = (faces[face] == before).all(axis=-1, keepdims=True)
                    faces[face] = np.where(same, ctx.faces[face], faces[face])
            extras[sketch.key] = faces
        main = main_sketch(spec)
        return replace(ctx, extras=extras, faces=ctx.faces if main is None else extras[main])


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
    The steps work on solid colors; each pixel gets its own alpha back at the end (SPEC-027).

    Attributes:
        light: Run ``apply_light`` (off for compose: its layers already have light).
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
        processed = {
            face: with_alpha_of(self._process(solid(img), ctx.spec, palette), img)
            for face, img in faces.items()
        }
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
        faces, frames = dict(ctx.require_faces()), dict(ctx.frames)
        for face, edits in ctx.spec.edits.items():
            if face not in faces:
                known = ", ".join(f"'{name}'" for name in ordered_faces(faces))
                msg = f"edits for face '{face}': this texture has: {known}"
                raise SpecError(msg)
            faces[face] = apply_patch(faces[face], edits)
            if face in frames:
                frames[face] = tuple(apply_patch(frame, edits) for frame in frames[face])
        main, extras = main_sketch(ctx.spec), ctx.extras
        if main is not None and main in extras:  # the same drawing, with a file of its own
            extras = {**extras, main: faces}
        return replace(ctx, faces=faces, frames=frames, extras=extras)


@dataclass(frozen=True)
class Animate:
    """Make every frame of an animated texture (SPEC-029).

    The stages that draw run once per drawn frame, each with its own layers; the calculated
    effects move the finished drawings. ``faces`` keeps the first frame.

    Attributes:
        make: The stages that draw a texture, the same ones a still texture uses.
    """

    make: tuple[Stage, ...]
    name: str = "animate"

    def _drawn(self, ctx: PipelineContext, frame: Frame | None) -> PipelineContext:
        spec = ctx.spec
        if frame is not None and spec.compose is not None:
            compose_spec = frame_compose(spec.compose, frame)
            spec = spec.model_copy(update={"compose": compose_spec})
        made = replace(ctx, spec=spec)
        for stage in self.make:
            made = stage(made)
        return replace(made, spec=ctx.spec)

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Draw the frames, then apply the effects.

        Raises:
            SpecError: A frame or an effect does not fit the texture.
        """
        animation = ctx.spec.animation
        if not isinstance(animation, Animation):
            msg = "the 'animate' stage needs 'animation' with frames or effects"
            raise GenerationError(msg)
        drawn = []
        for index, frame in enumerate(animation.frames or (None,)):
            try:
                drawn.append(self._drawn(ctx, frame))
            except SpecError as exc:
                if frame is None:
                    raise
                msg = f"frames[{index}]: {exc}"
                raise SpecError(msg) from exc
        first, count = drawn[0], animation.length
        tones = {} if ctx.spec.compose is None else paint_tones(_compose(ctx))
        _check_effects(animation, first.require_faces(), tones)
        frames = {
            face: apply_effects(
                [drawn[index % len(drawn)].require_faces()[face] for index in range(count)],
                animation.effects,
                face=face,
                seed=ctx.spec.seed,
                tones=tones,
            )
            for face in first.require_faces()
        }
        faces = {face: own[0] for face, own in frames.items()}
        return replace(first, faces=faces, frames=frames, timing=animation.timing())


def _check_effects(
    animation: Animation, faces: Mapping[Face, RGBAImage], tones: Mapping[str, Sequence[RGB]]
) -> None:
    """Refuse effects that would silently do nothing: an unknown face, a color nobody painted."""
    for index, effect in enumerate(animation.effects):
        unknown = [f"'{face}'" for face in effect.faces if face not in faces]
        if unknown:
            known = ", ".join(f"'{face}'" for face in ordered_faces(faces))
            msg = f"effects[{index}] moves face {', '.join(unknown)}: this texture has {known}"
            raise SpecError(msg)
        if isinstance(effect, Pulse) and effect.colors and not animation.frames:
            own = [img for face, img in faces.items() if not effect.faces or face in effect.faces]
            if not any(pulse_mask(img, effect, tones).any() for img in own):
                msg = f"effects[{index}]: no pixel has the colors {list(effect.colors)}"
                raise SpecError(msg)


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
            ctx.spec, ctx.palette, ctx.reference_mask, colors, painted_model(ctx.spec)
        )
        reports = {
            face: merge_frame_reports(
                [validate(img, vctx) for img in _distinct(ctx.frames.get(face, (still,)))]
            )
            for face, still in ctx.require_faces().items()
        }
        report = merge_reports(reports, ctx.spec)
        extra = animation_issues(ctx.frames) if ctx.frames else []
        for sketch in sketches(ctx.spec):
            own = ValidationContext.from_spec(
                ctx.spec, ctx.palette, None, colors, painted_model(_as_main(ctx.spec, sketch))
            )
            for img in ctx.extras.get(sketch.key, {}).values():
                found = validate(img, own).issues
                extra += [
                    issue.model_copy(update={"message": f"{sketch.where}: {issue.message}"})
                    for issue in found
                    if issue not in report.issues
                ]
        extra += block_issues(ctx) + armor_issues(ctx) + particle_issues(ctx)
        extra += gui_issues(ctx)
        if ctx.vanilla_frames > 1 and ctx.spec.animation is None:
            extra.append(still_issue(_vanilla(ctx.spec).texture, ctx.vanilla_frames))
        changed = shown_model(ctx.spec)[1]
        if changed:
            extra.append(angle_issue(changed))
        if ctx.spec.is_plant:
            report = report.model_copy(update={"issues": _of_plants(report.issues)})
            extra = list(_of_plants(extra))
        if extra:
            issues = tuple(sorted((*report.issues, *extra), key=_issue_order))
            report = report.model_copy(update={"issues": issues})
        return replace(ctx, report=report)


def _of_plants(issues: Sequence[Issue]) -> tuple[Issue, ...]:
    """Without what is only wrong in an item: leaves are apart and a crop fills its block."""
    return tuple(i for i in issues if i.code not in ("FRAGMENTED", "TOO_SMALL", "TOO_LARGE"))


def _as_main(spec: TextureSpec, sketch: Sketch) -> TextureSpec:
    return spec.model_copy(update={"compose": sketch.compose})


def _distinct(frames: Sequence[RGBAImage]) -> Sequence[RGBAImage]:
    """The frames to check: only the first one when nothing moves."""
    return frames[:1] if is_still(frames) else frames


def reference_row(reference: RGBAImage, result: RGBAImage) -> list[Panel]:
    """``REFERENCE | RESULT`` at about the same size, to compare a guided texture (SPEC-019).

    For an entity painted on a model, ``result`` is its front view.
    """
    zoom = zoom_to(result, REFERENCE_PANEL_SIDE)
    return [
        Panel("REFERENCE", upscale(fit_display(reference, REFERENCE_PANEL_SIDE), 1)),
        Panel("RESULT", upscale(zoom.image, zoom.factor)),
    ]


@dataclass(frozen=True)
class LoadComparison:
    """Load the game texture of ``compare_with`` for the preview (SPEC-023)."""

    load: VanillaLoader
    name: str = "load_comparison"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Read it from the version the spec uses, or the newest installed."""
        spec = ctx.spec
        if spec.compare_with is None:
            return ctx
        source = spec.compose or spec.vanilla
        version = source.version if source is not None else None
        if version is None and spec.target is not None:
            version = spec.target.version
        return replace(ctx, comparison=self.load(spec.compare_with, version))


def _drawing_rows(ctx: PipelineContext, model: ModelSpec | None) -> list[list[Panel]]:
    """The pixels, enlarged, and where the game shows them flat."""
    faces = ctx.require_faces()
    main = faces[_main_face(faces)]
    if ctx.spec.kind in (TextureKind.ENTITY, TextureKind.GUI) or model is not None:
        rows = entity_panels(main)
    elif ctx.spec.kind is TextureKind.BLOCK and not ctx.spec.is_plant:
        rows = block_panels(faces, ctx.palette)
    else:
        rows = item_panels(main, ctx.palette)
    moving = {face: own for face, own in ctx.frames.items() if not is_still(own)}
    if moving:
        rows.append(frames_row(moving[_main_face(moving)]))
    return rows


def _shape_rows(ctx: PipelineContext, model: ModelSpec | None) -> list[list[Panel]]:
    """The model in 3D, the armor on a player, the block on the ground."""
    if ctx.spec.armor is not None:
        return armor_rows(ctx, model)
    if ctx.spec.kind is TextureKind.PARTICLE:
        return particle_rows(ctx)
    if ctx.spec.gui is not None:
        return gui_rows(ctx)
    rows = [] if model is None else [model_views(ctx.require_faces()[Face.ALL], model)]
    return [*rows, *block_rows(ctx, model)] if ctx.spec.kind is TextureKind.BLOCK else rows


@dataclass(frozen=True)
class RenderPreview:
    """Compose the preview sheet (SPEC-009): item, block or entity sheet (SPEC-017).

    In mode='vanilla' a last row shows the vanilla texture next to the result; with
    ``compare_with``, another one shows the game texture to judge it against. With ``in_hand``,
    an item gets a row with the player holding it (SPEC-024), and a 3D one is drawn as a model
    everywhere (SPEC-031). An animated texture gets a row with
    its frames (SPEC-029).
    """

    name: str = "render_preview"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Render the sheet with the resolved palette."""
        faces = ctx.require_faces()
        main = faces[_main_face(faces)]
        model, _ = shown_model(ctx.spec)
        rows = [*_drawing_rows(ctx, model), *_shape_rows(ctx, model)]
        if ctx.spec.mode is Mode.VANILLA and ctx.source is not None:
            rows.append(comparison_row(ctx.source, main))
        if ctx.guide is not None and ctx.source is not None:
            result = main
            if model is not None:
                result = render_model(
                    main, model, 0.0, 0.0, model_scale(model, REFERENCE_PANEL_SIDE)
                )
            rows.append(reference_row(ctx.source, result))
        if ctx.comparison is not None:
            tiled = ctx.spec.kind is TextureKind.BLOCK and not ctx.spec.is_plant
            rows.append(game_row(main, ctx.comparison, tiled=tiled))
        pose = ctx.spec.in_hand
        if model is not None and isinstance(pose, HeldModel):
            rows.append(held_model_row(main, model, hold_model(model, pose)))
        elif pose is not None and not isinstance(pose, HeldModel):
            rows.append(held_row(main, pose))
        return replace(ctx, preview=compose_sheet(rows))
