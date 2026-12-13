"""CA5: a 16x16 block with its preview in under 1 s (``uv run pytest -m perf``)."""

import time
from pathlib import Path

import pytest

from helpers.specs import block_spec
from texture_gen.application import TextureService


@pytest.mark.perf
def test_block_with_preview_under_one_second(tmp_path: Path) -> None:
    service = TextureService(workdir=tmp_path)
    service.generate(block_spec(name="warmup"))
    start = time.perf_counter()
    service.generate(block_spec())
    assert time.perf_counter() - start < 1.0
