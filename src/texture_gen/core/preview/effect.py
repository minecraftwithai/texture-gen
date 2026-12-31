"""Play a particle effect: a strip of moments for the sheet and the images of a GIF (SPEC-040)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color import delta_e, srgb_to_oklab
from texture_gen.core.particle import Snapshot, curve, tint_at
from texture_gen.core.preview.ground import whole_block
from texture_gen.core.preview.model3d import draw_points, model_samples, sample_density
from texture_gen.core.preview.sheet import Panel
from texture_gen.domain.animation import TICKS_PER_SECOND
from texture_gen.domain.particle import ParticleMotion
from texture_gen.domain.types import RGBAImage

BLOCK = 16
"""Pixels of a block."""
DAY, NIGHT = (160, 190, 222), (22, 24, 34)
"""What is behind the effect."""
NIGHT_LIGHT = 0.4
"""Light at night: what does not glow is seen this dark."""
WIDEST = 4.0
"""Farthest from the center that is shown, in blocks."""
MOMENTS = 6
_YAW, _PITCH = 25.0, 15.0
_NEAREST = 1.0
_FILM_SIDE, _STRIP_SIDE = 256, 144
_MOST_ZOOM = 6
_OPAQUE = 255
_CUTOUT = 0.1
"""The game leaves out the pixels under this alpha."""
_UPPER = 75
"""Percentile of the pixels that says how much an image stands out."""


@dataclass(frozen=True, eq=False)
class Effect:
    """A particle and everything it does.

    Attributes:
        frames: Its images.
        motion: How it moves.
        ticks: The particles alive in each tick.
    """

    frames: Sequence[RGBAImage]
    motion: ParticleMotion
    ticks: Sequence[Snapshot]

    def reach(self) -> float:
        """Farthest a particle gets from the center along an axis, with its size, in blocks."""
        largest = max(size for _, size in self.motion.scale) * max(self.frames[0].shape[:2])
        spans = [float(np.abs(tick.positions).max()) for tick in self.ticks if len(tick)]
        return float(max(spans, default=0.0) + largest / BLOCK / 2)


@dataclass(frozen=True)
class _View:
    """How the effect is seen.

    Attributes:
        zoom: Screen pixels per pixel of a block.
        reach: Blocks shown to each side of the center.
    """

    zoom: int
    reach: float

    @property
    def size(self) -> tuple[int, int]:
        """``(height, width)``: the effect, and the whole block at its left."""
        side = math.ceil(2 * self.reach * BLOCK * self.zoom)
        return max(side, 2 * BLOCK * self.zoom), side + self.beside

    @property
    def beside(self) -> int:
        """Width taken by the block to compare with."""
        return math.ceil(1.6 * BLOCK * self.zoom)


def _view(effect: Effect, side: int) -> _View:
    reach = min(max(effect.reach(), _NEAREST), WIDEST)
    zoom = side // math.ceil(2 * reach * BLOCK)
    return _View(min(max(zoom, 1), _MOST_ZOOM), reach)


@cache
def _block(zoom: int) -> RGBAImage:
    atlas, model = whole_block()
    points, colors = model_samples(atlas, model, sample_density(zoom))
    return draw_points(points, colors, _YAW, _PITCH, zoom)


def _backdrop(view: _View, *, night: bool) -> NDArray[np.float64]:
    height, width = view.size
    out = np.empty((height, width, 3))
    out[:] = NIGHT if night else DAY
    block = _block(view.zoom)
    h, w = block.shape[:2]
    top, left = max((height - h) // 2, 0), max((view.beside - w) // 2, 0)
    seen = block[: height - top, :, 3] > 0
    light = NIGHT_LIGHT if night else 1.0
    out[top : top + h, left : left + w][seen] = block[: height - top][seen][:, :3] * light
    return out


def _on_screen(positions: NDArray[np.float64], view: _View) -> NDArray[np.float64]:
    """Column, row and depth of points in blocks: the view of the mobs, from a bit above."""
    yaw, pitch = math.radians(_YAW), math.radians(_PITCH)
    turn = np.array(
        [[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0], [-math.sin(yaw), 0, math.cos(yaw)]]
    )
    tilt = np.array(
        [[1, 0, 0], [0, math.cos(pitch), math.sin(pitch)], [0, -math.sin(pitch), math.cos(pitch)]]
    )
    x, y, z = (positions @ (tilt @ turn).T).T
    height, width = view.size
    middle = view.beside + (width - view.beside) / 2
    scale = BLOCK * view.zoom
    return np.stack([middle - x * scale, height / 2 - y * scale, z], axis=1)


def _stamp(
    image: RGBAImage, at: NDArray[np.float64], side: float, angle: float, shape: tuple[int, int]
) -> tuple[tuple[slice, slice], NDArray[np.uint8]] | None:
    """The pixels of a turned and enlarged image on the screen, and where they go."""
    h, w = image.shape[:2]
    zoom = side / max(h, w)
    if zoom <= 0:
        return None
    around = math.hypot(h, w) * zoom / 2 + 1
    left, right = max(math.floor(at[0] - around), 0), min(math.ceil(at[0] + around), shape[1])
    top, bottom = max(math.floor(at[1] - around), 0), min(math.ceil(at[1] + around), shape[0])
    if left >= right or top >= bottom:
        return None
    x = np.arange(left, right) + 0.5 - at[0]
    y = (np.arange(top, bottom) + 0.5 - at[1])[:, None]
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    cols = np.floor((x * c + y * s) / zoom + w / 2).astype(int)
    rows = np.floor((y * c - x * s) / zoom + h / 2).astype(int)
    inside = (cols >= 0) & (cols < w) & (rows >= 0) & (rows < h)
    texels = image[np.clip(rows, 0, h - 1), np.clip(cols, 0, w - 1)] * inside[..., None]
    return (slice(top, bottom), slice(left, right)), texels.astype(np.uint8)


def _draw(effect: Effect, tick: Snapshot, view: _View) -> list[RGBAImage]:
    """The effect at one tick, by day and at night."""
    motion = effect.motion
    scenes = [_backdrop(view, night=night) for night in (False, True)]
    lights = (1.0, 1.0 if motion.glow else NIGHT_LIGHT)
    at = _on_screen(tick.positions, view)
    sides = curve(motion.scale, tick.life) * max(effect.frames[0].shape[:2]) * view.zoom
    alphas, tints = curve(motion.alpha, tick.life), tint_at(motion, tick.life)
    for index in np.argsort(-at[:, 2], kind="stable"):
        image = effect.frames[tick.frames[index]]
        stamp = _stamp(image, at[index], sides[index], tick.angles[index], view.size)
        if stamp is None:
            continue
        place, texels = stamp
        alpha = texels[..., 3:] / _OPAQUE * alphas[index]
        alpha = np.where(alpha < _CUTOUT, 0.0, alpha)
        if motion.blend == "cutout":
            alpha = np.where(alpha > 0, 1.0, 0.0)
        color = texels[..., :3] * tints[index]
        for scene, light in zip(scenes, lights, strict=True):
            kept = 1.0 if motion.blend == "additive" else 1.0 - alpha
            scene[place] = np.minimum(scene[place] * kept + color * light * alpha, _OPAQUE)
    alpha_channel = np.full((*view.size, 1), _OPAQUE)
    return [np.rint(np.concatenate([s, alpha_channel], axis=2)).astype(np.uint8) for s in scenes]


def film(effect: Effect) -> tuple[list[RGBAImage], list[int]]:
    """The images of the GIF, by day and at night side by side, and their milliseconds."""
    view = _view(effect, _FILM_SIDE)
    images = [np.concatenate(_draw(effect, tick, view), axis=1) for tick in effect.ticks]
    return images, [1000 // TICKS_PER_SECOND] * len(images)


def moments(effect: Effect) -> list[list[Panel]]:
    """The effect at some moments, from its birth to its end: a row by day and one at night."""
    view = _view(effect, _STRIP_SIDE)
    last = len(effect.ticks) - 1
    picked = sorted({round(last * index / MOMENTS) for index in range(MOMENTS)})
    drawn = [_draw(effect, effect.ticks[tick], view) for tick in picked]
    return [
        [Panel(f"T{tick}", both[night]) for tick, both in zip(picked, drawn, strict=True)]
        for night in (0, 1)
    ]


def visibility(effect: Effect) -> tuple[float, float]:
    """How much the images stand out by day and at night: a color distance (OKLab)."""
    motion = effect.motion
    tint = tint_at(motion, np.linspace(0, 1, 5)).mean(axis=0)
    strongest = max(alpha for _, alpha in motion.alpha)
    texels = np.concatenate([frame.reshape(-1, 4) for frame in effect.frames])
    texels = texels[texels[:, 3] > 0].astype(np.float64)
    if not len(texels):
        return 0.0, 0.0
    alpha = texels[:, 3:] / _OPAQUE * strongest
    out = []
    for back, light in ((DAY, 1.0), (NIGHT, 1.0 if motion.glow else NIGHT_LIGHT)):
        kept = 1.0 if motion.blend == "additive" else 1.0 - alpha
        seen = np.minimum(np.array(back) * kept + texels[:, :3] * tint * light * alpha, _OPAQUE)
        far = delta_e(srgb_to_oklab(np.rint(seen).astype(np.uint8)), srgb_to_oklab(np.array(back)))
        out.append(float(np.percentile(far, _UPPER)))
    return out[0], out[1]
