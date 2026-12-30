"""SPEC-022 CA11: every example the guide and the instructions show works as written."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from helpers.vanilla import install
from texture_gen.adapters.mcp.server import INSTRUCTIONS
from texture_gen.application import TextureService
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
    assert [str(spec.kind) for spec in specs] == ["item", "block", "entity"]
    for spec in specs:
        assert spec.compose is not None
        assert spec.compose.is_drawn
        assert service.generate(spec).report.passed


def test_instruction_examples_work(service: TextureService) -> None:
    specs = _instruction_specs()
    assert specs
    for data in specs:
        assert service.generate(TextureSpec.model_validate(data)).report.passed


def test_the_instructions_lead_to_drawing() -> None:
    assert "get_drawing_guide" in INSTRUCTIONS
    assert "compose.faces" in INSTRUCTIONS
    assert "list_generators" not in INSTRUCTIONS
    assert "3 rounds" not in INSTRUCTIONS
