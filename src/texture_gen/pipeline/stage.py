"""The ``Stage`` protocol: one step of a pipeline."""

from typing import Protocol

from texture_gen.pipeline.context import PipelineContext


class Stage(Protocol):
    """Takes a context and returns an updated copy. ``name`` identifies it in errors and timings."""

    @property
    def name(self) -> str:
        """Short snake_case name, e.g. ``'downscale'``."""
        ...

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Run the step."""
        ...
