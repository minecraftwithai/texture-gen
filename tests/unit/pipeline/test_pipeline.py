"""``Pipeline``: runs stages in order, times them and wraps failures (CA3)."""

from dataclasses import replace

import numpy as np
import pytest

from helpers.specs import block_spec
from texture_gen.domain.types import Face
from texture_gen.errors import GenerationError, SpecError
from texture_gen.pipeline import Pipeline, PipelineContext, start_context


class Mark:
    def __init__(self, name: str) -> None:
        self.name = name

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        faces = dict(ctx.faces)
        faces[Face.ALL] = np.full((1, 1, 4), len(faces), dtype=np.uint8)
        return replace(ctx, faces=faces, timings={**ctx.timings, "seen_" + self.name: 0.0})


class Boom:
    name = "boom"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        msg = "unknown generator 'lava': use one of: ore, stone"
        raise SpecError(msg)


def test_stages_run_in_order_and_are_timed() -> None:
    ctx = Pipeline((Mark("a"), Mark("b"))).run(start_context(block_spec()))
    assert list(ctx.timings) == ["seen_a", "a", "seen_b", "b"]
    assert all(seconds >= 0.0 for seconds in ctx.timings.values())


def test_stage_names() -> None:
    assert Pipeline((Mark("a"), Boom())).stage_names == ("a", "boom")


def test_failure_names_the_stage_and_chains_the_cause() -> None:
    with pytest.raises(GenerationError) as info:
        Pipeline((Mark("a"), Boom(), Mark("never"))).run(start_context(block_spec()))
    error = info.value
    assert error.stage == "boom"
    assert isinstance(error.__cause__, SpecError)
    assert "stage 'boom' failed" in str(error)
    assert "use one of: ore, stone" in str(error)


def test_start_context_seeds_the_rng() -> None:
    spec = block_spec(seed=7)
    a, b = start_context(spec).rng.random(4), start_context(spec).rng.random(4)
    assert np.array_equal(a, b)
    assert start_context(spec).faces == {}
