"""The preview of a screen: as large as it can be, at its real size, and all of it (SPEC-042)."""

from collections.abc import Sequence

import numpy as np

from texture_gen.core.preview.sheet import MAX_SHEET_SIDE, PAD, Panel, compose_sheet
from texture_gen.core.preview.upscale import upscale, zoom_to
from texture_gen.core.screen.check import TextWatch
from texture_gen.core.screen.draw import Art, backdrop, draw, view
from texture_gen.core.screen.layout import Placed, Rect
from texture_gen.domain.report import Issue
from texture_gen.domain.screen import ScreenSpec
from texture_gen.domain.types import RGBAImage

_WIDEST = MAX_SHEET_SIDE - 2 * PAD
_LARGE, _SMALL = 1000, 420
"""Height of the enlarged view, and of the row under it."""
_FRAME = (255, 210, 60)


def _framed(img: RGBAImage, rect: Rect) -> RGBAImage:
    """The whole content with the window marked."""
    out = img.copy()
    top, left = max(rect.y, 0), max(rect.x, 0)
    bottom, right = min(rect.bottom, img.shape[0]) - 1, min(rect.right, img.shape[1]) - 1
    if top <= bottom and left <= right:
        out[[top, bottom], left : right + 1, :3] = _FRAME
        out[top : bottom + 1, [left, right], :3] = _FRAME
    return out


def _smooth(img: RGBAImage, room: tuple[int, int]) -> RGBAImage:
    """Reduced by an average, so that thin lines and texts do not vanish."""
    every = max(1, -(-img.shape[1] // room[0]), -(-img.shape[0] // room[1]))
    if every == 1:
        return img
    height, width = (side // every * every for side in img.shape[:2])
    cells = img[:height, :width].reshape(height // every, every, width // every, every, 4)
    return np.rint(cells.mean(axis=(1, 3))).astype(np.uint8)


def screen_sheet(
    screen: ScreenSpec, placed: Sequence[Placed], art: Art
) -> tuple[RGBAImage, list[Issue]]:
    """The sheet with the screen, and what is hard to read on it."""
    watch = TextWatch()
    moving = [one for one in placed if not one.fixed]
    content = backdrop(screen, screen.content)
    draw(content, moving, art, watch)
    window = Rect(*screen.scroll, *screen.window)
    seen = content
    if screen.canvas is not None:
        seen = view(content, window, backdrop(screen, screen.window))
    draw(seen, [one for one in placed if one.fixed], art, watch)

    width, height = screen.window
    factor = max(min(_WIDEST // width, _LARGE // height), 1)
    large = zoom_to(seen, max(width, height) * factor) if width * factor <= _WIDEST else None
    shown = zoom_to(seen, _WIDEST) if large is None else large
    rows = [[Panel(f"SCREEN {shown.label}", upscale(shown.image, shown.factor))]]
    under = []
    if shown.factor > 1:
        under.append(Panel("REAL SIZE", _smooth(seen, (_WIDEST, _SMALL))))
    if screen.canvas is not None:
        used = under[0].image.shape[1] + PAD if under else 0
        whole = _smooth(_framed(content, window), (_WIDEST - used, _SMALL))
        under.append(Panel(f"ALL OF IT {screen.canvas[0]}×{screen.canvas[1]}", whole))
    return compose_sheet([*rows, under] if under else rows), watch.issues()
