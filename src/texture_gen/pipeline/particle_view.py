"""What the preview and the report say about particles (SPEC-040)."""

from dataclasses import dataclass, replace

import numpy as np

from texture_gen.core.particle import MAX_TICKS, most_alive, play
from texture_gen.core.preview import Panel, frames_row
from texture_gen.core.preview.effect import WIDEST, Effect, moments, visibility
from texture_gen.domain.report import Issue
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.pipeline.context import PipelineContext

MOST_ALIVE = 100
"""Particles of one emitter alive at once above which the game may slow down."""
_BARELY_SEEN = 0.12
_GRAY = 24
"""Most a light gray pixel strays from gray, in 8-bit steps."""
_LIGHT = 128


def particle_frames(ctx: PipelineContext) -> list[RGBAImage]:
    """The images of a particle, in order."""
    return [faces[Face.ALL] for faces in ctx.extras.values()] or [ctx.require_faces()[Face.ALL]]


@dataclass(frozen=True)
class PlayMotion:
    """Move the particles, for the report, the preview and the GIF."""

    name: str = "play_motion"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Simulate the effect, if the spec says how it moves."""
        particle = ctx.spec.particle
        if particle is None or particle.motion is None:
            return ctx
        frames = particle_frames(ctx)
        ticks = play(particle.motion, len(frames), particle.seed)
        return replace(ctx, effect=Effect(frames, particle.motion, ticks))


def particle_rows(ctx: PipelineContext) -> list[list[Panel]]:
    """The frames, and the effect at some moments by day and at night."""
    frames = particle_frames(ctx)
    rows = [frames_row(frames)] if len(frames) > 1 else []
    return rows if ctx.effect is None else [*rows, *moments(ctx.effect)]


def _warning(code: str, message: str, hint: str) -> Issue:
    return Issue(severity=Severity.WARNING, code=code, message=message, hint=hint)


def _colored(frames: list[RGBAImage]) -> bool:
    texels = np.concatenate([frame.reshape(-1, 4) for frame in frames]).astype(int)
    texels = texels[texels[:, 3] > 0][:, :3]
    if not len(texels):
        return False
    strays = texels.max(axis=1) - texels.min(axis=1)
    return bool(np.median(strays) > _GRAY or np.median(texels.max(axis=1)) < _LIGHT)


def particle_issues(ctx: PipelineContext) -> list[Issue]:
    """Effects that are hard to see, heavy for the game, or that leave the view."""
    effect = ctx.effect
    if effect is None:
        return []
    issues = []
    places = zip(("by day", "at night"), visibility(effect), strict=True)
    dim = [name for name, seen in places if seen < _BARELY_SEEN]
    if dim:
        issues.append(
            _warning(
                "PARTICLE_DIM",
                f"the particles can hardly be seen {' or '.join(dim)}",
                "Use a color farther from the background, 'glow' for the night, or blend other "
                "than 'additive' for the day",
            )
        )
    alive = most_alive(effect.motion)
    if alive > MOST_ALIVE:
        issues.append(
            _warning(
                "PARTICLE_COUNT",
                f"up to {alive} particles alive at once per emitter, more than {MOST_ALIVE}",
                "Fewer and larger ones look better and weigh less: lower 'count' or 'lifetime', or "
                "raise 'every'",
            )
        )
    if (reach := effect.reach()) > WIDEST:
        issues.append(
            _warning(
                "PARTICLE_FAR",
                f"the particles go {reach:.1f} blocks away: the preview shows {WIDEST:g}",
                "Lower 'speed', 'lifetime' or the size of the emitter, unless it should be large",
            )
        )
    if effect.motion.tint and _colored(particle_frames(ctx)):
        issues.append(
            _warning(
                "PARTICLE_TINT",
                "'tint' multiplies the colors of the drawing, which are not light gray",
                "Draw it in white and light gray, or remove 'tint'",
            )
        )
    if effect.motion.lifetime[1] > MAX_TICKS:
        issues.append(
            Issue(
                severity=Severity.INFO,
                code="PARTICLE_LONG",
                message=f"the preview shows only the first {MAX_TICKS} ticks",
                hint="The mod gets the whole life",
            )
        )
    return issues
