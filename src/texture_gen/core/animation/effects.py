"""Calculated movements: each one is a function of the frame number that closes the cycle.

Frame ``k`` of ``n`` depends only on ``k / n`` through whole turns, so the frame after the last
one would be the first one again.
"""

import math
from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import oklab_to_srgb, srgb_to_oklab
from texture_gen.domain.animation import Effect, Flicker, Pulse, Scroll, Shine
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.errors import SpecError

type RGB = tuple[int, int, int]
type Tones = Mapping[str, Sequence[RGB]]
"""The colors each name (a legend character, a material) paints."""
type Mask = NDArray[np.bool_]

_TAU = 2.0 * math.pi
_WAVE = 9.0
"""Rows between two crests of a flame."""


def _lighter(img: RGBAImage, mask: Mask, amount: float) -> RGBAImage:
    """``img`` with the colors of ``mask`` moved in lightness (hue and alpha stay)."""
    out = img.copy()
    if amount == 0 or not mask.any():
        return out
    lab = np.asarray(srgb_to_oklab(img[mask][:, :3]), dtype=np.float64)
    lab[:, 0] = np.clip(lab[:, 0] + amount, 0.0, 1.0)
    out[mask, :3] = np.rint(np.asarray(oklab_to_srgb(lab)) * 255.0).astype(np.uint8)
    return out


def _scroll(img: RGBAImage, effect: Scroll, index: int, count: int) -> RGBAImage:
    shifts = []
    for side, turns, name in ((img.shape[0], effect.y, "y"), (img.shape[1], effect.x, "x")):
        total = side * turns
        if total % count:
            good = [n for n in range(2, abs(total) + 1) if total % n == 0]
            msg = (
                f"scroll {name}={turns} moves {abs(total)} pixels, which {count} frames cannot "
                f"share equally: use {', '.join(map(str, good))} frames"
            )
            raise SpecError(msg)
        shifts.append(index * total // count)
    return np.roll(img, shifts, axis=(0, 1))


def _named_colors(effect: Pulse, tones: Tones) -> list[RGB]:
    colors: list[RGB] = []
    for name in effect.colors:
        if name in tones:
            colors += tones[name]
        elif name.startswith("#"):
            try:
                red, green, blue = bytes.fromhex(name[1:7])
            except ValueError as exc:
                msg = f"pulse color {name!r} is not '#RRGGBB'"
                raise SpecError(msg) from exc
            colors.append((red, green, blue))
        else:
            known = ", ".join(repr(key) for key in tones) or "none: use '#RRGGBB'"
            msg = f"pulse color {name!r} is not in the legend or the materials ({known})"
            raise SpecError(msg)
    return colors


def pulse_mask(img: RGBAImage, effect: Pulse, tones: Tones) -> Mask:
    """The visible pixels a pulse moves."""
    visible = img[..., 3] > 0
    if not effect.colors:
        return visible
    chosen = np.zeros_like(visible)
    for color in _named_colors(effect, tones):
        chosen |= np.all(img[..., :3] == color, axis=-1)
    return visible & chosen


def _shine_mask(img: RGBAImage, effect: Shine, index: int, count: int) -> Mask:
    ys, xs = np.indices(img.shape[:2])
    diagonal = np.asarray(ys + xs)
    visible = np.asarray(img[..., 3] > 0)
    if not visible.any():
        return visible
    first, last = int(diagonal[visible].min()), int(diagonal[visible].max())
    center = first - effect.width + index * (last - first + 2 * effect.width) / count
    return np.asarray(visible & (np.abs(diagonal - center) < effect.width / 2 + 1e-9))


def _flicker(img: RGBAImage, effect: Flicker, step: tuple[int, int], seed: int) -> RGBAImage:
    height, width = img.shape[:2]
    first, second = np.random.default_rng(seed).uniform(0.0, _TAU, 2)
    rows = np.arange(height)
    turn = _TAU * step[0] / step[1]
    wave = 0.65 * np.sin(turn + _TAU * rows / _WAVE + first)
    wave += 0.35 * np.sin(2 * turn + _TAU * rows / (_WAVE / 2) + second)
    reach = effect.amount * (1.0 - rows / max(height - 1, 1))
    shift = np.rint(wave * reach * 1.2).clip(-effect.amount, effect.amount).astype(np.intp)
    columns = np.clip(np.arange(width)[None, :] - shift[:, None], 0, width - 1)
    return np.asarray(img[rows[:, None], columns])


def _window(img: RGBAImage, effect: Effect) -> tuple[slice, slice]:
    height, width = img.shape[:2]
    if effect.area is None:
        return slice(None), slice(None)
    x, y, w, h = effect.area
    if x + w > width or y + h > height:
        msg = f"the area {list(effect.area)} of '{effect.type}' goes past the {width}x{height} face"
        raise SpecError(msg)
    return slice(y, y + h), slice(x, x + w)


def apply_effects(
    frames: Sequence[RGBAImage],
    effects: Sequence[Effect],
    *,
    face: Face = Face.ALL,
    seed: int = 0,
    tones: Tones | None = None,
) -> tuple[RGBAImage, ...]:
    """Move the frames of one face.

    Args:
        frames: The drawing of each frame (the same one repeated, when nothing else moves).
        effects: Movements, applied in order.
        face: Which face it is, for the effects limited to some faces.
        seed: Seed of the flicker.
        tones: Colors of the legend characters and materials, for ``pulse``.

    Returns:
        The finished frames.

    Raises:
        SpecError: An area off the face, an unknown color or a scroll in uneven steps.
    """
    own = [effect for effect in effects if not effect.faces or face in effect.faces]
    finished = []
    for index, frame in enumerate(frames):
        out, plain = frame.copy(), frame.copy()  # plain: moved, but with the colors as drawn
        for effect in own:
            window = _window(frame, effect)
            step = (index, len(frames))
            match effect:
                case Scroll():
                    out[window] = _scroll(out[window], effect, *step)
                    plain[window] = _scroll(plain[window], effect, *step)
                case Flicker():
                    out[window] = _flicker(out[window], effect, step, seed)
                    plain[window] = _flicker(plain[window], effect, step, seed)
                case Pulse():
                    mask = pulse_mask(plain[window], effect, tones or {})
                    phase = (1.0 - math.cos(_TAU * index / len(frames))) / 2.0
                    out[window] = _lighter(out[window], mask, effect.amount * phase)
                case Shine():
                    mask = _shine_mask(plain[window], effect, *step)
                    out[window] = _lighter(out[window], mask, effect.amount)
        finished.append(out)
    return tuple(finished)
