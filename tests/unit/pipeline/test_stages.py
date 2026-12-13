"""Stage guards: a pipeline built in the wrong order fails with a clear message."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from helpers.specs import block_spec, item_reference_spec
from texture_gen.domain.types import Face
from texture_gen.errors import GenerationError, SpecError
from texture_gen.pipeline import Pipeline, resolve_spec, start_context
from texture_gen.pipeline.stages import (
    Downscale,
    Generate,
    LoadReference,
    PostProcess,
    Preprocess,
    ResolvePalette,
    Validate,
)


@pytest.mark.parametrize(
    ("stage", "message"),
    [
        (Generate(), "'resolve_palette' must run before"),
        (Validate(), "there is no texture yet"),
    ],
)
def test_missing_inputs_are_reported(stage: object, message: str) -> None:
    with pytest.raises(GenerationError, match=message):
        Pipeline((stage,)).run(start_context(block_spec()))  # type: ignore[arg-type]


def test_reference_stages_need_a_reference() -> None:
    def never(path: object) -> np.ndarray:
        raise AssertionError

    with pytest.raises(GenerationError) as info:
        Pipeline((LoadReference(never),)).run(start_context(block_spec()))
    assert isinstance(info.value.__cause__, SpecError)


def test_unresolved_outline_is_rejected() -> None:
    ctx = replace(start_context(block_spec()), faces={Face.ALL: np.zeros((16, 16, 4), np.uint8)})
    with pytest.raises(GenerationError, match="resolve_spec"):
        Pipeline((ResolvePalette(), PostProcess())).run(ctx)


def test_reference_stages_need_a_source(tmp_path: Path) -> None:
    spec = resolve_spec(item_reference_spec(tmp_path / "s.png", palette={"preset": "vanilla_iron"}))
    for stage in (Preprocess(), Downscale()):
        with pytest.raises(GenerationError, match="'load_reference' must run before"):
            Pipeline((ResolvePalette(), stage)).run(start_context(spec))
