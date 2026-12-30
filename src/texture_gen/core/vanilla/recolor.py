"""Recolor selected pixels by moving their colors in OKLab, keeping the vanilla shading."""

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.extract import ACHROMATIC_CHROMA, HUE_GAP
from texture_gen.core.color.oklab import color_to_oklab, oklab_to_srgb, srgb_to_oklab
from texture_gen.domain.base import Area
from texture_gen.domain.color import Color
from texture_gen.domain.types import RGBAImage
from texture_gen.domain.vanilla import ColorCount, RecolorSpec
from texture_gen.errors import SpecError

type Mask = NDArray[np.bool_]
type Floats = NDArray[np.float64]

_CHANNEL_MAX = 255.0
_TWO_PI = 2.0 * math.pi


def _lab(img: RGBAImage) -> Floats:
    return np.asarray(srgb_to_oklab(img[..., :3]), dtype=np.float64)


def _chroma_hue(lab: Floats) -> tuple[Floats, Floats]:
    return np.hypot(lab[..., 1], lab[..., 2]), np.arctan2(lab[..., 2], lab[..., 1])


def _hue_distance(a: Floats | float, b: float) -> Floats:
    diff = np.abs(np.asarray(a, dtype=np.float64) - b) % _TWO_PI
    return np.minimum(diff, _TWO_PI - diff)


def candidate_mask(img: RGBAImage, base: RGBAImage | None = None) -> Mask:
    """Pixels a recolor may touch: visible ones, and with ``base`` only those that differ from it.

    Visible means alpha > 0, so semi-transparent parts (a slime's outer layer) change too.

    Raises:
        SpecError: If ``base`` has another size.
    """
    visible = img[..., 3] > 0
    if base is None:
        return visible
    if base.shape != img.shape[-3:]:
        msg = (
            f"the vanilla 'base' is {base.shape[1]}x{base.shape[0]} but the texture is "
            f"{img.shape[-2]}x{img.shape[-3]}: pick a base of the same size (e.g. 'block/stone')"
        )
        raise SpecError(msg)
    return visible & np.any(img != base, axis=-1)


def area_mask(shape: tuple[int, ...], area: Area | None) -> Mask:
    """Pixels inside ``area`` (``x, y, width, height``); every pixel when it is ``None``.

    Raises:
        SpecError: If the rectangle goes past the texture (the message gives its size).
    """
    height, width = shape[-3:-1]
    mask = np.zeros((height, width), dtype=bool)
    if area is None:
        mask[...] = True
        return mask
    x, y, w, h = area
    if x + w > width or y + h > height:
        msg = (
            f"recolor area [x={x}, y={y}, width={w}, height={h}] goes past the {width}x{height} "
            f"texture: x + width must be at most {width} and y + height at most {height}"
        )
        raise SpecError(msg)
    mask[y : y + h, x : x + w] = True
    return mask


def _dominant_hue(chroma: Floats, hue: Floats, pool: Mask) -> float | None:
    chromatic = pool & (chroma >= ACHROMATIC_CHROMA)
    hues = np.unique(hue[chromatic])
    if len(hues) == 0:
        return None
    pixel_hues = hue[chromatic]
    counts = [int(np.count_nonzero(_hue_distance(pixel_hues, float(h)) <= HUE_GAP)) for h in hues]
    return float(hues[int(np.argmax(counts))])


def select_colors(img: RGBAImage, pool: Mask, source: Color | str, *, has_base: bool) -> Mask:
    """Pixels of ``pool`` chosen by one rule (see ``RecolorSpec.source``).

    ``'auto'`` with a base: the whole pool. ``'auto'`` without one: the colors near the dominant
    hue. A color: the chromatic colors within 30° of its hue.
    """
    if source == "auto" and has_base:
        return pool.copy()
    chroma, hue = _chroma_hue(_lab(img))
    if isinstance(source, Color):
        target: float | None = float(_chroma_hue(np.asarray(color_to_oklab(source), np.float64))[1])
    else:
        target = _dominant_hue(chroma, hue, pool)
    if target is None:
        return np.zeros_like(pool)
    return pool & (chroma >= ACHROMATIC_CHROMA) & (_hue_distance(hue, target) <= HUE_GAP)


def transfer(img: RGBAImage, mask: Mask, to: Color) -> RGBAImage:
    """Move the colors of ``mask`` so their average becomes ``to``, keeping their differences.

    In OKLab: lightness shifts by the target minus the mean; chroma scales by the target over the
    mean; hue rotates by the hue difference. A grey selection takes the target hue and chroma.

    Args:
        img: RGBA image.
        mask: Pixels to change.
        to: Target average color.

    Returns:
        A copy with only ``mask`` changed (alpha kept).
    """
    out = img.copy()
    if not mask.any():
        return out
    lab = _lab(img)[mask]
    chroma, hue = _chroma_hue(lab)
    goal = np.asarray(color_to_oklab(to), dtype=np.float64)
    goal_chroma, goal_hue = (float(v) for v in _chroma_hue(goal))
    lightness = lab[:, 0] + (goal[0] - lab[:, 0].mean())
    mean_chroma = float(chroma.mean())
    if mean_chroma < ACHROMATIC_CHROMA:
        new_chroma = np.full_like(chroma, goal_chroma)
        new_hue = np.full_like(hue, goal_hue)
    else:
        weights = chroma
        mean_hue = math.atan2(
            float((np.sin(hue) * weights).sum()), float((np.cos(hue) * weights).sum())
        )
        new_chroma = chroma * (goal_chroma / mean_chroma)
        new_hue = hue + (goal_hue - mean_hue)
    moved = np.stack(
        [lightness, new_chroma * np.cos(new_hue), new_chroma * np.sin(new_hue)], axis=-1
    )
    rgb = np.rint(np.asarray(oklab_to_srgb(moved), dtype=np.float64) * _CHANNEL_MAX)
    out[mask, :3] = rgb.astype(np.uint8)
    return out


def recolor(
    img: RGBAImage, rules: Sequence[RecolorSpec], base: RGBAImage | None = None
) -> RGBAImage:
    """Apply recolor rules in order; a pixel changed by one rule is not touched again.

    Each rule moves its selection as a group (see :func:`transfer`), using the original colors.
    A rule with ``area`` only looks inside that rectangle.

    Args:
        img: The vanilla texture, RGBA ``(H, W, 4)``, or its frames ``(N, H, W, 4)``: they move
            as one group, so a color is the same in every frame.
        rules: Recolor rules.
        base: Texture ``img`` is drawn over (e.g. stone under an ore), or ``None``.

    Returns:
        The recolored texture; the drawing, alpha and unselected pixels are unchanged.

    Raises:
        SpecError: A rule selects nothing, an area goes past the texture, or ``base`` has
            another size.
    """
    pool = candidate_mask(img, base)
    out = img.copy()
    for index, rule in enumerate(rules):
        region = pool & area_mask(img.shape, rule.area)
        chosen = select_colors(img, region, rule.source, has_base=base is not None)
        if not chosen.any():
            source = rule.source if isinstance(rule.source, str) else rule.source.to_hex()
            where = "" if rule.area is None else f" in area {list(rule.area)}"
            msg = (
                f"recolor[{index}] (source={source!r}) selected no pixel{where}: use a 'source' "
                "color taken from get_vanilla_texture, or check 'base' and 'area'"
            )
            raise SpecError(msg)
        out[chosen] = transfer(img, chosen, rule.to)[chosen]
        pool = pool & ~chosen
    return out


def color_counts(img: RGBAImage) -> list[ColorCount]:
    """Visible colors (alpha > 0) of ``img`` with their pixel counts, most used first (ties by hex).

    The alpha is not part of the color: the same RGB at two alphas counts as one color.
    """
    pixels = img[img[..., 3] > 0][:, :3]
    if len(pixels) == 0:
        return []
    values, counts = np.unique(pixels, axis=0, return_counts=True)
    items = [
        (Color.from_rgba(*(int(c) for c in value)), int(count))
        for value, count in zip(values, counts, strict=True)
    ]
    items.sort(key=lambda item: (-item[1], item[0].to_hex()))
    return [ColorCount(color=color, pixels=count) for color, count in items]
