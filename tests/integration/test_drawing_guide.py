"""SPEC-022 CA11: every example the guide and the instructions show works as written."""

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from conftest import GoldenCheck
from helpers.vanilla import install
from texture_gen.adapters.mcp.server import INSTRUCTIONS
from texture_gen.application import TextureService
from texture_gen.domain.sketch import sketches
from texture_gen.domain.spec import TextureSpec
from texture_gen.infra.vanilla import VanillaLibrary


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    install(tmp_path / "mc", "1.0", "2020-01-01T00:00:00+00:00")
    return TextureService(
        tmp_path / "out", vanilla=VanillaLibrary(tmp_path / "mc", tmp_path / "cache")
    )


def _instruction_specs() -> list[dict[str, Any]]:
    """Every ``{"name": ...}`` JSON object in the instructions."""
    decoder = json.JSONDecoder()
    return [
        decoder.raw_decode(INSTRUCTIONS, match.start())[0]
        for match in re.finditer(r'\{"name": "[a-z_]+", "kind"', INSTRUCTIONS)
    ]


def test_guide_examples_work(service: TextureService) -> None:
    blocks = re.findall(r"```json\n(.*?)```", service.drawing_guide(), flags=re.DOTALL)
    specs = [TextureSpec.model_validate_json(block) for block in blocks]
    kinds = [*["item"] * 4, "block", "block", "entity", "entity", "gui", "particle"]
    assert sorted(str(spec.kind) for spec in specs) == sorted(kinds)
    for spec in specs:
        assert spec.compose is not None
        drawn = [spec.compose, *(sketch.compose for sketch in sketches(spec))]
        assert any(one.is_drawn or one.model is not None for one in drawn)
        assert service.generate(spec).report.passed


def test_golden_greatsword(service: TextureService, golden: GoldenCheck) -> None:
    """SPEC-023 CA7: the sword the user approved, made of bands and a grid."""
    blocks = re.findall(r"```json\n(.*?)```", service.drawing_guide(), flags=re.DOTALL)
    (sword,) = [block for block in blocks if '"obsidian_greatsword"' in block]
    result = service.generate(TextureSpec.model_validate_json(sword))
    with Image.open(result.texture_paths[0]) as img:
        golden("compose/obsidian_greatsword", np.asarray(img.convert("RGBA")))


def test_instruction_examples_work(service: TextureService) -> None:
    specs = _instruction_specs()
    assert specs
    for data in specs:
        assert service.generate(TextureSpec.model_validate(data)).report.passed


def test_the_instructions_show_a_band(service: TextureService) -> None:
    """SPEC-023 CA6."""
    band = json.JSONDecoder().raw_decode(INSTRUCTIONS, INSTRUCTIONS.index('{"type": "band"'))[0]
    legend = {"k": "#102030", "l": "#e0e0f0", "b": "#8090a0", "d": "#405060"}
    spec = {"name": "blade", "kind": "item", "mode": "compose"}
    compose = {"legend": legend, "layers": [{"shape": band}]}
    assert service.generate(TextureSpec.model_validate(spec | {"compose": compose})).report.passed
    assert "compare_with" in INSTRUCTIONS


def test_the_instructions_fit_where_they_are_read() -> None:
    """Some clients cut them at about 4,900 characters: the end would never be seen."""
    assert len(INSTRUCTIONS) < 4500


def test_the_instructions_lead_to_drawing() -> None:
    assert "get_drawing_guide" in INSTRUCTIONS
    assert "compose.faces" in INSTRUCTIONS
    assert "list_generators" not in INSTRUCTIONS
    assert "3 rounds" not in INSTRUCTIONS
