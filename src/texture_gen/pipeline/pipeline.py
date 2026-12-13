"""Runs stages in order (Chain of Responsibility), timing each one."""

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace

from texture_gen.errors import GenerationError
from texture_gen.pipeline.context import PipelineContext
from texture_gen.pipeline.stage import Stage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pipeline:
    """An ordered list of stages.

    Attributes:
        stages: The stages, run first to last.
    """

    stages: Sequence[Stage]

    @property
    def stage_names(self) -> tuple[str, ...]:
        """The names of the stages, in order."""
        return tuple(stage.name for stage in self.stages)

    def run(self, ctx: PipelineContext) -> PipelineContext:
        """Run every stage on ``ctx``.

        Args:
            ctx: Initial context (see :func:`start_context`).

        Returns:
            The final context; ``timings`` gains the seconds spent in each stage.

        Raises:
            GenerationError: If a stage raises; ``stage`` names it and the original exception is
                chained as the cause.
        """
        for stage in self.stages:
            start = time.perf_counter()
            try:
                ctx = stage(ctx)
            except Exception as exc:
                msg = f"stage {stage.name!r} failed: {exc}"
                raise GenerationError(msg, stage=stage.name) from exc
            elapsed = time.perf_counter() - start
            ctx = replace(ctx, timings={**ctx.timings, stage.name: elapsed})
            logger.debug("stage %s took %.1f ms", stage.name, elapsed * 1000)
        return ctx
