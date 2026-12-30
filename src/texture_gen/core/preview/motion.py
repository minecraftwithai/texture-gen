"""How an animated texture is shown: a row of frames in the sheet and a GIF (SPEC-029)."""

import math
from collections.abc import Mapping, Sequence

import numpy as np

from texture_gen.core.preview.sheet import Panel
from texture_gen.core.preview.slot import inventory_slot
from texture_gen.core.preview.upscale import zoom_to
from texture_gen.domain.animation import TICKS_PER_SECOND, Timing
from texture_gen.domain.types import RGBAImage

FRAMES_SHOWN = 8
"""Most frames in the row (evenly spaced when there are more)."""
FRAME_TARGET = 96
GIF_TARGET = 192
GIF_FRAMES = 160
"""Most frames in the GIF; blended ones are skipped evenly beyond that."""
_TICK_MS = 1000 // TICKS_PER_SECOND


def _in_slot(img: RGBAImage, target: int) -> RGBAImage:
    zoom = zoom_to(img, target)
    return inventory_slot(zoom.image, zoom.factor)


def frames_row(frames: Sequence[RGBAImage]) -> list[Panel]:
    """Up to :data:`FRAMES_SHOWN` frames side by side, each with its number."""
    count = len(frames)
    shown = min(count, FRAMES_SHOWN)
    picked = [index * count // shown for index in range(shown)]
    return [Panel(f"F{index}", _in_slot(frames[index], FRAME_TARGET)) for index in picked]


def _blend(first: RGBAImage, second: RGBAImage, share: float) -> RGBAImage:
    mixed = first.astype(np.float64) * (1.0 - share) + second.astype(np.float64) * share
    return np.asarray(np.rint(mixed).astype(np.uint8))


def gif_frames(
    faces: Mapping[str, Sequence[RGBAImage]], timing: Timing, *, tiled: bool
) -> tuple[list[RGBAImage], list[int]]:
    """The images of the GIF and the milliseconds each one stays.

    Args:
        faces: The frames of every moving face; they are shown side by side.
        timing: Order and duration; with ``interpolate`` the blended steps are drawn too.
        tiled: Show each texture repeated 2×2 (blocks).
    """
    schedule = timing.schedule
    steps: list[tuple[int, int, float, int]] = []  # frame, next one, share of it, ticks
    for at, (index, ticks) in enumerate(schedule):
        after = schedule[(at + 1) % len(schedule)][0]
        if timing.interpolate:
            steps += [(index, after, tick / ticks, 1) for tick in range(ticks)]
        else:
            steps.append((index, index, 0.0, ticks))
    stride = math.ceil(len(steps) / GIF_FRAMES)
    images, durations = [], []
    for at in range(0, len(steps), stride):
        first, second, share, _ = steps[at]
        shown = []
        for frames in faces.values():
            img = _blend(frames[first], frames[second], share)
            shown.append(_in_slot(np.tile(img, (2, 2, 1)) if tiled else img, GIF_TARGET))
        images.append(np.concatenate(shown, axis=1))
        durations.append(_TICK_MS * sum(ticks for *_, ticks in steps[at : at + stride]))
    return images, durations
