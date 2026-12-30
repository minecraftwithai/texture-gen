"""Cut, stretch and fill the pieces of a screen, as the game does (SPEC-041)."""

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color import srgb_to_oklab
from texture_gen.domain.gui import Direction, GuiPiece, Sheet, Stretch
from texture_gen.domain.types import RGBAImage

type Looks = Mapping[str, RGBAImage]

_SAME_LIGHT = 0.05
"""OKLab lightness that is hardly told apart."""
_STEP = 0.04
"""Smallest jump between two copies that shows."""


def join(sheet: Sheet, drawings: Mapping[str, Looks]) -> RGBAImage:
    """Put every drawing in its place."""
    width, height = sheet.size
    out = np.zeros((height, width, 4), dtype=np.uint8)
    for piece, places in sheet.places.items():
        for look, (x, y) in places.items():
            img = drawings[piece][look]
            out[y : y + img.shape[0], x : x + img.shape[1]] = img
    return out


def cut(img: RGBAImage, sheet: Sheet, piece: GuiPiece) -> dict[str, RGBAImage]:
    """Every look of a piece, from the sheet."""
    width, height = piece.size
    return {
        look: img[y : y + height, x : x + width]
        for look, (x, y) in sheet.places[piece.name].items()
    }


def _slices(size: int, before: int, after: int, wanted: int) -> NDArray[np.intp]:
    """The column (or row) of the piece each one of the result shows."""
    middle = size - before - after
    at = np.arange(wanted)
    repeated = before + (at - before) % middle
    out = np.where(at < before, at, repeated)
    return np.where(at >= wanted - after, at - wanted + size, out)


def stretched(img: RGBAImage, stretch: Stretch, size: tuple[int, int]) -> RGBAImage:
    """A piece at ``(width, height)``."""
    (height, width), (wide, tall) = img.shape[:2], size
    if stretch.type == "stretch":
        cols, rows = np.arange(wide) * width // wide, np.arange(tall) * height // tall
    else:
        left, top, right, bottom = stretch.borders
        cols, rows = _slices(width, left, right, wide), _slices(height, top, bottom, tall)
    return img[np.ix_(rows, cols)]


def filled(empty: RGBAImage, full: RGBAImage, direction: Direction, value: float) -> RGBAImage:
    """A bar at ``value``, from 0 to 1: the full drawing covers its part of the empty one."""
    height, width = empty.shape[:2]
    across = direction in ("right", "left")
    shown = round(min(max(value, 0.0), 1.0) * (width if across else height))
    out = empty.copy()
    match direction:
        case "right":
            out[:, :shown] = full[:, :shown]
        case "left":
            out[:, width - shown :] = full[:, width - shown :]
        case "down":
            out[:shown] = full[:shown]
        case "up":
            out[height - shown :] = full[height - shown :]
    return out


def _light(img: RGBAImage) -> NDArray[np.float64]:
    """OKLab colors with the alpha as a fourth channel; nothing where there is no paint."""
    alpha = img[..., 3:].astype(np.float64) / 255
    return np.concatenate([srgb_to_oklab(img[..., :3]) * alpha, alpha], axis=-1)


def same_light(one: RGBAImage, other: RGBAImage) -> bool:
    """Whether two looks differ only in hue: the same for who does not tell colors apart."""
    apart = np.abs(_light(one) - _light(other))[..., [0, 3]]
    return bool(apart.max() < _SAME_LIGHT)


def _broken(strip: NDArray[np.float64]) -> NDArray[np.bool_]:
    """The rows of a strip whose end does not go on at its beginning when repeated sideways."""
    if strip.shape[1] < 2:  # noqa: PLR2004 - one column always goes on
        return np.zeros(strip.shape[0], dtype=bool)
    inside = np.linalg.norm(np.diff(strip, axis=1), axis=-1).max(axis=1)
    jump = np.linalg.norm(strip[:, 0] - strip[:, -1], axis=-1)
    return np.asarray((jump > _STEP) & (jump > 1.5 * inside))


def seams(img: RGBAImage, stretch: Stretch) -> tuple[list[int], list[int]]:
    """``(rows, columns)`` of a piece that show a line where they repeat."""
    if stretch.type == "stretch":
        return [], []
    left, top, right, bottom = stretch.borders
    height, width = img.shape[:2]
    seen = _light(img)
    rows = _broken(seen[:, left : width - right])
    columns = _broken(seen[top : height - bottom].transpose(1, 0, 2))
    return np.flatnonzero(rows).tolist(), np.flatnonzero(columns).tolist()
