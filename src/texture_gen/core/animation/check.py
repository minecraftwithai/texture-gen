"""What the report says about an animation, beyond each frame on its own."""

from collections.abc import Mapping, Sequence

import numpy as np

from texture_gen.domain.animation import LONG_ANIMATION
from texture_gen.domain.report import Issue, Report
from texture_gen.domain.types import Face, RGBAImage, Severity

_MAX_LISTED = 6


def is_still(frames: Sequence[RGBAImage]) -> bool:
    """Whether every frame is the same image."""
    return all(np.array_equal(frame, frames[0]) for frame in frames[1:])


def animation_issues(frames: Mapping[Face, Sequence[RGBAImage]]) -> list[Issue]:
    """``SAME_FRAMES`` and ``LONG_ANIMATION`` for the frames of every face."""
    issues = []
    if all(is_still(own) for own in frames.values()):
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="SAME_FRAMES",
                message="every frame is the same: nothing moves",
                hint="Change something in 'frames', or raise 'amount' of the effect",
            )
        )
    count = max(len(own) for own in frames.values())
    if count > LONG_ANIMATION:
        issues.append(
            Issue(
                severity=Severity.INFO,
                code="LONG_ANIMATION",
                message=f"{count} frames: the game's own animations have up to about 50",
                hint="Use fewer frames with a larger 'frametime' or interpolate=true",
            )
        )
    return issues


def still_issue(texture: str, count: int) -> Issue:
    """``STILL_FRAME``: a game texture that moves was used as a still one."""
    return Issue(
        severity=Severity.INFO,
        code="STILL_FRAME",
        message=f"{texture} has {count} frames in the game: only the first one was used",
        hint='Set "animation": "vanilla" to recolor all of them and keep the game\'s timing',
    )


def _where(indexes: Sequence[int], count: int) -> str:
    if len(indexes) == count:
        return ""
    listed = ", ".join(map(str, indexes[:_MAX_LISTED]))
    more = "..." if len(indexes) > _MAX_LISTED else ""
    return f" (frame {listed}{more})" if len(indexes) == 1 else f" (frames {listed}{more})"


def merge_frame_reports(reports: Sequence[Report]) -> Report:
    """One report for the frames of a face: the first one's metrics, each issue code once.

    An issue that some frames do not have says in which frames it appears.
    """
    found: dict[str, tuple[Issue, list[int]]] = {}
    for index, report in enumerate(reports):
        for issue in report.issues:
            _, indexes = found.setdefault(issue.code, (issue, []))
            if index not in indexes:
                indexes.append(index)
    issues = tuple(
        issue.model_copy(update={"message": issue.message + _where(indexes, len(reports))})
        for issue, indexes in found.values()
    )
    return reports[0].model_copy(update={"issues": issues})
