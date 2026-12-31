"""Quality metrics of a texture (``Metrics``), measured once per validation."""

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage

from texture_gen.core.color.oklab import delta_e, srgb_to_oklab
from texture_gen.core.downscale.base import make_grid
from texture_gen.core.model.uv import solid_mask
from texture_gen.core.reference import reference_distance
from texture_gen.core.validation.context import ValidationContext
from texture_gen.core.validation.thresholds import (
    REFERENCE_CELL_OPAQUE,
    TILING_SIGMAS,
    TRANSPARENT_PAIR_DELTA,
)
from texture_gen.domain.color import Palette
from texture_gen.domain.report import Metrics
from texture_gen.domain.types import RGBAImage, TextureKind

type Mask = NDArray[np.bool_]
type Floats = NDArray[np.float64]

_TRANSPARENT = -1
_OUTSIDE = -2
_EPS = 1e-9
_EIGHT_CONNECTED = np.ones((3, 3), dtype=bool)


def opaque_mask(img: RGBAImage) -> Mask:
    """Pixels that are painted: every visible one (alpha > 0), see-through ones too (SPEC-027)."""
    return np.asarray(img[..., 3] > 0, dtype=np.bool_)


def _rgb_codes(img: RGBAImage) -> NDArray[np.int64]:
    """One integer per pixel: ``0xRRGGBB``, or -1 if transparent."""
    rgb = img[..., :3].astype(np.int64)
    codes = (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]
    return np.where(opaque_mask(img), codes, _TRANSPARENT)


def color_count(img: RGBAImage) -> int:
    """Distinct RGB colors among the opaque pixels."""
    codes = _rgb_codes(img)
    return int(np.unique(codes[codes != _TRANSPARENT]).size)


def palette_compliance(img: RGBAImage, palette: Palette) -> float:
    """Fraction of opaque pixels whose RGB is a palette color (1 if nothing is opaque)."""
    codes = _rgb_codes(img)
    opaque = codes[codes != _TRANSPARENT]
    if opaque.size == 0:
        return 1.0
    allowed = [(r << 16) | (g << 8) | b for r, g, b, _ in (c.rgba for c in palette.colors)]
    return float(np.isin(opaque, allowed).mean())


def orphan_pixels(img: RGBAImage, wrap: bool) -> int:
    """Opaque pixels with no 8-connected neighbor of the same color.

    Diagonal neighbors count, so pixel-art diagonals (staircase outlines, blades) are not orphans.

    Args:
        img: RGBA image ``(H, W, 4)``.
        wrap: Treat opposite borders as neighbors (seamless blocks).
    """
    codes = _rgb_codes(img)
    height, width = codes.shape
    padded = np.pad(codes, 1, mode="wrap") if wrap else np.pad(codes, 1, constant_values=_OUTSIDE)
    neighbors = [
        padded[1 + dy : 1 + dy + height, 1 + dx : 1 + dx + width]
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
        if (dy, dx) != (0, 0)
    ]
    same = np.logical_or.reduce([n == codes for n in neighbors])
    return int(np.count_nonzero((codes != _TRANSPARENT) & ~same))


def contrast(img: RGBAImage) -> float:
    """Range of OKLab lightness ``L`` over the opaque pixels (0 if fewer than one)."""
    opaque = opaque_mask(img)
    if not opaque.any():
        return 0.0
    lightness = srgb_to_oklab(img[opaque][:, :3])[:, 0]
    return float(lightness.max() - lightness.min())


def _pair_delta(lab_a: Floats, opaque_a: Mask, lab_b: Floats, opaque_b: Mask) -> Floats:
    """ΔE_OK between pixel pairs: 0 if both transparent, ``TRANSPARENT_PAIR_DELTA`` if one is."""
    both = opaque_a & opaque_b
    one = opaque_a ^ opaque_b
    delta = np.asarray(delta_e(lab_a, lab_b), dtype=np.float64)
    return np.where(both, delta, np.where(one, TRANSPARENT_PAIR_DELTA, 0.0))


def _axis_score(lab: Floats, opaque: Mask) -> float:
    """Seam continuity between the last and first column, compared with the interior columns."""
    if lab.shape[1] < 2:  # noqa: PLR2004
        return 1.0
    interior = _pair_delta(lab[:, 1:], opaque[:, 1:], lab[:, :-1], opaque[:, :-1]).mean(axis=0)
    seam = float(_pair_delta(lab[:, 0], opaque[:, 0], lab[:, -1], opaque[:, -1]).mean())
    reference = float(interior.mean() + TILING_SIGMAS * interior.std())
    if seam <= reference or seam < _EPS:
        return 1.0
    return reference / seam


def tiling_score(img: RGBAImage) -> float:
    """How seamlessly the texture tiles, from 0 to 1 (1: the seams look like any interior line).

    For each axis, the mean ΔE_OK across the wrap seam is compared with the mean ΔE_OK of every
    interior line: up to mean + ``TILING_SIGMAS`` standard deviations it scores 1, above it
    ``reference / seam``. The result is the worse axis.

    Args:
        img: RGBA image ``(H, W, 4)``.

    Returns:
        The score; transparent pixels count as different from opaque ones.
    """
    lab = srgb_to_oklab(img[..., :3]).astype(np.float64)
    opaque = opaque_mask(img)
    horizontal = _axis_score(lab, opaque)
    vertical = _axis_score(lab.transpose(1, 0, 2), opaque.T)
    return min(horizontal, vertical)


def _iou(a: Mask, b: Mask) -> float:
    union = np.count_nonzero(a | b)
    return 1.0 if union == 0 else np.count_nonzero(a & b) / union


def components(mask: Mask) -> int:
    """Number of 8-connected opaque pieces (a diagonal line of pixels is one piece)."""
    _, count = ndimage.label(mask, structure=_EIGHT_CONNECTED)
    return int(count)


def symmetry(mask: Mask) -> float | None:
    """Best IoU of the silhouette with its mirror: left-right, or across the anti-diagonal.

    The anti-diagonal is the axis of a sword drawn from bottom-left to top-right (square only).
    ``None`` if nothing is opaque.
    """
    if not mask.any():
        return None
    scores = [_iou(mask, mask[:, ::-1])]
    if mask.shape[0] == mask.shape[1]:
        scores.append(_iou(mask, mask[::-1, ::-1].T))
    return max(scores)


def reduce_mask(mask: Mask, size: int) -> Mask:
    """Reduce a full-resolution mask to ``(size, size)`` by area: a cell is set if >= 50% is."""
    grid = make_grid(mask.astype(np.uint8), size)
    fraction = grid.count(mask) / grid.counts
    return np.asarray(fraction >= REFERENCE_CELL_OPAQUE, dtype=np.bool_).reshape(size, size)


def silhouette_iou(mask: Mask, reference: Mask) -> float:
    """IoU between the texture silhouette and the reference silhouette reduced to its size."""
    return _iou(mask, reduce_mask(reference, mask.shape[0]))


def measure(img: RGBAImage, ctx: ValidationContext) -> Metrics:
    """Measure every metric that applies to ``ctx.kind`` (the others stay ``None``).

    Args:
        img: RGBA image ``(H, W, 4)``; any alpha above 0 counts as painted.
        ctx: Kind, palette, reference mask and tiling expectation.

    Returns:
        The metrics.
    """
    mask = opaque_mask(img)
    values: dict[str, float | int | None] = {
        "color_count": color_count(img),
        "palette_compliance": (
            None if ctx.palette is None else palette_compliance(img, ctx.palette)
        ),
        "contrast": contrast(img),
    }
    match ctx.kind:
        case TextureKind.BLOCK:
            values["orphan_pixels"] = orphan_pixels(img, wrap=ctx.wraps)
            values["tiling_score"] = tiling_score(img)
        case TextureKind.ITEM:
            values["orphan_pixels"] = orphan_pixels(img, wrap=ctx.wraps)
            values["coverage"] = float(mask.mean())
            values["components"] = components(mask)
            values["symmetry"] = symmetry(mask)
            if ctx.reference_mask is not None:
                values["silhouette_iou"] = silhouette_iou(mask, ctx.reference_mask)
        case TextureKind.GUI:
            values["height"], values["width"] = (int(n) for n in img.shape[:2])
        case TextureKind.PARTICLE:
            values["coverage"] = float(mask.mean())
        case TextureKind.ENTITY:
            values["coverage"] = float((img[..., 3] > 0).mean())
            values["height"], values["width"] = (int(n) for n in img.shape[:2])
            if ctx.model is not None:
                solid = solid_mask(ctx.model)
                painted = (img[..., 3] > 0) & solid
                values["uv_coverage"] = float(painted.sum() / max(int(solid.sum()), 1))
    if ctx.reference_colors is not None:
        values["reference_distance"] = reference_distance(img, ctx.reference_colors)
    return Metrics.model_validate(values)
