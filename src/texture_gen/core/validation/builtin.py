"""Built-in rules: each turns a metric into an issue with a hint for the spec."""

import numpy as np

from texture_gen.core.model.uv import unpainted_faces, uv_mask
from texture_gen.core.postprocess.outline import silhouette_edge
from texture_gen.core.validation import thresholds as t
from texture_gen.core.validation.context import ValidationContext
from texture_gen.core.validation.rules import register_rule
from texture_gen.domain.report import Issue, Metrics
from texture_gen.domain.sizes import GAME_SIZES, LARGE_SIZE, MIP_STEP, nearest_game_size
from texture_gen.domain.types import RGBAImage, Severity, TextureKind

BOTH = frozenset({TextureKind.ITEM, TextureKind.BLOCK})
"""Items and blocks. Not every kind: an entity atlas only gets the rules that name it."""
ALL_KINDS = frozenset(TextureKind)
SHADED = BOTH | {TextureKind.ENTITY}
"""What needs light and shadow: a particle may be one tone."""
ITEM = frozenset({TextureKind.ITEM})
ENTITY = frozenset({TextureKind.ENTITY})
_LISTED_FACES = 8
"""UNPAINTED_FACE names at most this many faces."""
BLOCK = frozenset({TextureKind.BLOCK})


def _issue(severity: Severity, code: str, message: str, hint: str) -> list[Issue]:
    return [Issue(severity=severity, code=code, message=message, hint=hint)]


@register_rule("TOO_MANY_COLORS", ALL_KINDS)
def too_many_colors(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """More colors than ``post.max_colors`` (error), or an entity past its limit (warning)."""
    count = metrics.color_count
    if count is None:
        return []
    if ctx.max_colors is not None:
        if count <= ctx.max_colors:
            return []
        return _issue(
            Severity.ERROR,
            "TOO_MANY_COLORS",
            f"{count} colors, more than max_colors={ctx.max_colors}",
            "Reduce palette.max_colors or enable post.clamp",
        )
    if ctx.kind is not TextureKind.ENTITY or count <= t.ENTITY_MAX_COLORS:
        return []
    return _issue(
        Severity.WARNING,
        "TOO_MANY_COLORS",
        f"{count} colors, more than the {t.ENTITY_MAX_COLORS} expected in a mob texture",
        "Check the recolor rules: a 'source' that is too broad, or overlapping 'area's",
    )


@register_rule("ORPHANS", BOTH)
def orphans(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Pixels with no neighbor of the same color."""
    count = metrics.orphan_pixels
    if count is None or count <= t.MAX_ORPHANS:
        return []
    return _issue(
        Severity.WARNING,
        "ORPHANS",
        f"{count} orphan pixels (no neighbor of the same color, diagonals included)",
        "Fine for a sparkle or an eye; if they are mistakes, fix them in the grid"
        if ctx.drawn
        else "Enable post.remove_orphans",
    )


@register_rule("LOW_CONTRAST", SHADED)
def low_contrast(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Lightness range too small to read the shading."""
    value = metrics.contrast
    if value is None or not metrics.color_count or value >= t.CONTRAST_MIN:
        return []
    return _issue(
        Severity.WARNING,
        "LOW_CONTRAST",
        f"lightness range {value:.3f} (OKLab L) is below {t.CONTRAST_MIN}",
        "Increase ramp contrast or steps",
    )


@register_rule("OFF_REFERENCE_COLORS", ALL_KINDS)
def off_reference_colors(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Colors far from the reference image that guides the texture (SPEC-019)."""
    value = metrics.reference_distance
    if value is None or value <= t.MAX_REFERENCE_DISTANCE:
        return []
    return _issue(
        Severity.WARNING,
        "OFF_REFERENCE_COLORS",
        f"colors are {value:.3f} (OKLab) away from the reference, above {t.MAX_REFERENCE_DISTANCE}",
        "Use 'ref:N' colors from analyze_reference for the main materials",
    )


@register_rule("NOT_SEAMLESS", BLOCK)
def not_seamless(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Block whose borders do not continue each other."""
    score = metrics.tiling_score
    if not ctx.expect_seamless or score is None or score >= t.SEAMLESS_MIN:
        return []
    message = f"tiling_score {score:.3f} is below {t.SEAMLESS_MIN}: the seams show when tiled"
    if ctx.drawn:
        hint = "Fine for a framed block; else make the border pixels continue on the opposite side"
        return _issue(Severity.WARNING, "NOT_SEAMLESS", message, hint)
    return _issue(Severity.ERROR, "NOT_SEAMLESS", message, "Set post.tiling='seamless'")


@register_rule("FRAGMENTED", ITEM)
def fragmented(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Item made of separate pieces."""
    count = metrics.components
    if count is None or count <= t.MAX_COMPONENTS:
        return []
    return _issue(
        Severity.WARNING,
        "FRAGMENTED",
        f"{count} separate opaque pieces (8-connected); an item is usually one",
        "Try downscale.method='edge_aware'",
    )


@register_rule("UNUSUAL_SIZE", BOTH | {TextureKind.PARTICLE})
def unusual_size(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """A size the game does not use for this kind: allowed, but worth knowing (SPEC-026)."""
    size = max(img.shape[:2])
    known = GAME_SIZES[ctx.kind]
    if size in known:
        return []
    blurs = ctx.kind is TextureKind.BLOCK and size % MIP_STEP != 0
    sizes = ", ".join(f"{side}x{side}" for side in known)
    message = f"{size}x{size} is not a size Minecraft uses for a {ctx.kind} ({sizes})"
    if blurs:
        message += f"; a side that is not a multiple of {MIP_STEP} makes every distant block worse"
    return _issue(
        Severity.WARNING if blurs or size > LARGE_SIZE else Severity.INFO,
        "UNUSUAL_SIZE",
        message,
        f"Set size={nearest_game_size(ctx.kind, size)}, unless the user asked for this size",
    )


@register_rule("FAINT_PIXELS", ALL_KINDS)
def faint_pixels(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Pixels so transparent that the game leaves them out (SPEC-027)."""
    count = int(((img[..., 3] > 0) & (img[..., 3] < t.FAINT_ALPHA)).sum())
    if count == 0:
        return []
    return _issue(
        Severity.INFO,
        "FAINT_PIXELS",
        f"{count} pixels are less than 10% opaque: the game may not draw them",
        "Use an alpha of 1a or more ('#RRGGBB1a'), or leave the pixels empty",
    )


@register_rule("TOO_SMALL", ITEM)
def too_small(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Item that fills too little of the canvas."""
    coverage = metrics.coverage
    if coverage is None or coverage >= t.COVERAGE_MIN:
        return []
    return _issue(
        Severity.WARNING,
        "TOO_SMALL",
        f"the item covers {coverage:.0%} of the canvas, less than {t.COVERAGE_MIN:.0%}",
        "Adjust reference.crop padding",
    )


@register_rule("TOO_LARGE", ITEM)
def too_large(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Item that fills almost the whole canvas."""
    coverage = metrics.coverage
    if coverage is None or coverage <= t.COVERAGE_MAX:
        return []
    return _issue(
        Severity.WARNING,
        "TOO_LARGE",
        f"the item covers {coverage:.0%} of the canvas, more than {t.COVERAGE_MAX:.0%}",
        "Adjust reference.crop padding",
    )


@register_rule("SILHOUETTE_LOSS", ITEM)
def silhouette_loss(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Silhouette far from the reference image."""
    iou = metrics.silhouette_iou
    if iou is None or iou >= t.SILHOUETTE_IOU_MIN:
        return []
    return _issue(
        Severity.WARNING,
        "SILHOUETTE_LOSS",
        f"silhouette IoU with the reference is {iou:.2f}, below {t.SILHOUETTE_IOU_MIN}",
        "Use edge_aware or simplify the reference",
    )


@register_rule("PURE_BLACK_OUTLINE", ITEM)
def pure_black_outline(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Outline pixels in pure black, unless asked for."""
    if ctx.allow_black_outline:
        return []
    edge = img[silhouette_edge(img)]
    black = int(np.count_nonzero(np.all(edge[:, :3] == 0, axis=1)))
    if black == 0:
        return []
    return _issue(
        Severity.WARNING,
        "PURE_BLACK_OUTLINE",
        f"{black} outline pixels are pure black #000000",
        "Use outline='darken_base'",
    )


@register_rule("UNPAINTED_FACE", ENTITY)
def unpainted_face(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Faces of solid parts with transparent pixels: holes in the mob (SPEC-020)."""
    if ctx.model is None:
        return []
    faces = unpainted_faces(ctx.model, img[..., 3] > 0)
    if not faces:
        return []
    listed = ", ".join(faces[:_LISTED_FACES]) + (" ..." if len(faces) > _LISTED_FACES else "")
    return _issue(
        Severity.WARNING,
        "UNPAINTED_FACE",
        f"{len(faces)} face(s) have transparent pixels: {listed}",
        "Add a layer with that part (and face), e.g. a 'fill' as the first layer of the part",
    )


@register_rule("PAINT_OUTSIDE_UV", ENTITY)
def paint_outside_uv(img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
    """Painted pixels no face of the model shows (SPEC-020)."""
    if ctx.model is None:
        return []
    count = int(((img[..., 3] > 0) & ~uv_mask(ctx.model)).sum())
    if count == 0:
        return []
    return _issue(
        Severity.INFO,
        "PAINT_OUTSIDE_UV",
        f"{count} painted pixels are outside every face of the model (never seen in the game)",
        "Use 'part' and 'face' on the layers instead of atlas coordinates",
    )
