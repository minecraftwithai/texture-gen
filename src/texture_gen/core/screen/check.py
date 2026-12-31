"""What usually goes wrong in a screen (SPEC-042)."""

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from texture_gen.core.color import srgb_to_oklab
from texture_gen.core.screen.draw import ICON, Art, line_points
from texture_gen.core.screen.layout import Placed, Rect, lay_out
from texture_gen.domain.report import Issue
from texture_gen.domain.screen import SMALLEST, WHITE, ScreenSpec
from texture_gen.domain.types import RGBAImage, Severity

_CONTRAST = 0.3
"""Smallest difference of lightness (OKLab) between a text and what is behind it."""
_SHADOW_HELPS = 0.1
_LISTED = 8


def _issue(code: str, message: str, hint: str, severity: Severity = Severity.WARNING) -> Issue:
    return Issue(severity=severity, code=code, message=message, hint=hint)


@dataclass(eq=False)
class TextWatch:
    """Looks at what is behind each text while the screen is drawn."""

    faint: list[str] = field(default_factory=list)

    def __call__(self, placed: Placed, img: RGBAImage) -> None:
        """Compare the lightness of the text with the pixels under it."""
        element, rect = placed.element, placed.rect
        if element.type != "text":
            return
        behind = img[max(rect.y, 0) : max(rect.bottom, 0), max(rect.x, 0) : max(rect.right, 0), :3]
        if not behind.size:
            return
        color = np.array((element.color or WHITE).rgba[:3], dtype=np.uint8)
        apart = np.abs(srgb_to_oklab(behind)[..., 0] - srgb_to_oklab(color)[..., 0])
        wanted = _CONTRAST - (_SHADOW_HELPS if element.shadow else 0)
        if float(np.median(apart)) < wanted:
            self.faint.append(element.id)

    def issues(self) -> list[Issue]:
        """A warning per text that is hard to read."""
        return [
            _issue(
                "SCREEN_CONTRAST",
                f"{name}: the text is almost as light as what is behind it",
                "Change its color, or put it on a piece that is darker or lighter",
            )
            for name in self.faint
        ]


def _inside(one: Placed, other: Placed) -> bool:
    return one.element.id in other.parents or other.element.id in one.parents


def _overlaps(placed: Sequence[Placed]) -> list[Issue]:
    solid = [one for one in placed if one.element.type not in ("group", "line")]
    out = []
    for index, one in enumerate(solid):
        for other in solid[index + 1 :]:
            if one.fixed != other.fixed or _inside(one, other) or not one.rect.meets(other.rect):
                continue
            out.append(
                _issue(
                    "SCREEN_OVERLAP",
                    f"{other.element.id} covers part of {one.element.id}",
                    "Move one of them; if one belongs on the other, make it its child",
                )
            )
    return out


def _crossings(placed: Sequence[Placed]) -> list[Issue]:
    solid = [one for one in placed if one.element.type not in ("group", "line")]
    by_id = {one.element.id: one for one in placed}
    out = []
    for line in placed:
        if line.element.link is None:
            continue
        ends = [by_id[end] for end in line.element.link]
        points = line_points(line.path)
        for one in solid:
            joined = any(one is end or _inside(one, end) for end in ends)
            around = one.element.id in line.parents or any(
                one.element.id in end.parents for end in ends
            )
            if joined or around or one.fixed != line.fixed:
                continue
            rect = one.rect
            if any(rect.x <= x < rect.right and rect.y <= y < rect.bottom for x, y in points):
                out.append(
                    _issue(
                        "SCREEN_LINE",
                        f"{line.element.id} goes over {one.element.id}, which it does not join",
                        "Move the element, or use the other 'route'",
                    )
                )
    return out


def _outside(placed: Sequence[Placed], screen: ScreenSpec) -> list[str]:
    window, content = Rect(0, 0, *screen.window), Rect(0, 0, *screen.content)
    return [
        one.element.id
        for one in placed
        if one.element.type != "group" and not (window if one.fixed else content).holds(one.rect)
    ]


def _texts(placed: Sequence[Placed], art: Art) -> list[Issue]:
    by_id, out = {one.element.id: one for one in placed}, []
    for one in placed:
        if one.element.type != "text":
            continue
        holder = next((by_id[p] for p in reversed(one.parents) if by_id[p].rect.width), None)
        if holder is not None and not holder.rect.holds(one.rect):
            out.append(
                _issue(
                    "SCREEN_TEXT",
                    f"{one.element.id}: the text ({one.rect.width}x{one.rect.height}) does not fit "
                    f"in {holder.element.id} ({holder.rect.width}x{holder.rect.height})",
                    "Use fewer words, 'wrap', or a larger piece: the game does not cut texts",
                )
            )
        font = art.letters()
        missing = sorted({c for c in one.element.text or "" if c != "\n" and not font.knows(c)})
        if missing:
            out.append(
                _issue(
                    "SCREEN_LETTER",
                    f"{one.element.id}: the preview has no drawing for {' '.join(missing)}",
                    "The game may show it with another width",
                    Severity.INFO,
                )
            )
    return out


def _icons(placed: Sequence[Placed], art: Art) -> list[Issue]:
    out = []
    for one in placed:
        if one.element.type != "icon":
            continue
        height, width = art.icons[one.element.texture or ""].shape[:2]
        if width > one.rect.width or height > one.rect.height:
            out.append(
                _issue(
                    "SCREEN_ICON",
                    f"{one.element.id}: {one.element.texture} is {width}x{height}, shown at "
                    f"{one.rect.width}x{one.rect.height}",
                    f"Icons on the screen are {ICON}x{ICON}: details of a larger one are lost",
                )
            )
    return out


def _too_small(placed: Sequence[Placed], screen: ScreenSpec, art: Art) -> list[Issue]:
    """What leaves the smallest interface the game uses."""
    if screen.window == SMALLEST:
        return []
    least = screen.model_copy(update={"window": SMALLEST})
    known = set(_outside(placed, screen))
    lost = [
        one for one in _outside(lay_out(screen, art.measure, SMALLEST), least) if one not in known
    ]
    if not lost:
        return []
    listed = ", ".join(lost[:_LISTED]) + (" …" if len(lost) > _LISTED else "")
    return [
        _issue(
            "SCREEN_SMALL",
            f"in the smallest window, {SMALLEST[0]}x{SMALLEST[1]}, these leave it: {listed}",
            "Make the screen smaller, or anchor them to the center or to the sides",
        )
    ]


def screen_issues(placed: Sequence[Placed], screen: ScreenSpec, art: Art) -> list[Issue]:
    """Texts that do not fit, things over others, lines in the way, what cannot be seen."""
    where = "the window" if screen.canvas is None else "the canvas"
    outside = [
        _issue(
            "SCREEN_OUTSIDE",
            f"{name} is not all inside {where}",
            "Check 'at' and 'anchor'" + ("" if screen.canvas is None else ", or enlarge 'canvas'"),
        )
        for name in _outside(placed, screen)
    ]
    return [
        *outside,
        *_texts(placed, art),
        *_overlaps(placed),
        *_crossings(placed),
        *_icons(placed, art),
        *_too_small(placed, screen, art),
    ]
