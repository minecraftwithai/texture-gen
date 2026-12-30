"""Movement of animated textures (SPEC-029): the calculated effects and what to warn about."""

from texture_gen.core.animation.check import (
    animation_issues,
    is_still,
    merge_frame_reports,
    still_issue,
)
from texture_gen.core.animation.effects import RGB, apply_effects, pulse_mask

__all__ = [
    "RGB",
    "animation_issues",
    "apply_effects",
    "is_still",
    "merge_frame_reports",
    "pulse_mask",
    "still_issue",
]
