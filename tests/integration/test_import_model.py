"""SPEC-030: open a Blockbench model, paint it and get the same project back."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from helpers.blockbench import box, group, painted, project, write
from helpers.custom_model import crab
from texture_gen.application import TextureService
from texture_gen.domain.spec import TextureSpec
from texture_gen.errors import SpecError
from texture_gen.infra.image_io import load_image


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out")


def _spec(model: str, *layers: dict[str, Any], name: str = "again") -> TextureSpec:
    base = {"shape": {"type": "sprite", "name": model}}
    compose = {"model": model, "layers": [base, *layers], "legend": {"z": "#ff00ff"}}
    data = {"name": name, "kind": "entity", "mode": "compose", "compose": compose}
    return TextureSpec.model_validate(data)


def _file(tmp_path: Path) -> Path:
    elements = [
        box("head", [-4, 20, -4], [4, 28, 4], [0, 0]),
        box("horn", [-1, 28, -1], [1, 32, 1], [32, 0], origin=[0, 28, 0], rotation=[20, 0, 0]),
    ]
    tree = [group("b", "Body", [group("h", "Head", ["head", "horn"], origin=[0, 20, 0])])]
    return write(tmp_path / "thing.bbmodel", project(elements, tree))


# --- CA1 -------------------------------------------------------------------------------------
def test_what_the_tool_made_comes_back_the_same(service: TextureService) -> None:
    first = service.generate(TextureSpec.model_validate(crab()))
    assert first.model_path is not None
    imported = service.import_model(first.model_path, "old_crab")
    assert imported.model.texture == "old_crab"
    second = service.generate(_spec("old_crab"))
    np.testing.assert_array_equal(
        load_image(second.texture_paths[0]), load_image(first.texture_paths[0])
    )
    np.testing.assert_array_equal(
        load_image(second.preview_paths[0]), load_image(first.preview_paths[0])
    )


# --- CA4 -------------------------------------------------------------------------------------
def test_the_project_keeps_everything_but_the_texture(
    service: TextureService, tmp_path: Path
) -> None:
    path = _file(tmp_path)
    original = json.loads(path.read_text())
    imported = service.import_model(path, "thing")
    assert [part.name for part in imported.model.parts] == ["head", "head_horn"]
    assert imported.bounds["head"] == ((-4, 20, -4), (4, 28, 4))
    assert imported.animations == ("walk",)
    dot = {
        "part": "head",
        "face": "front",
        "shape": {"type": "grid", "x": 1, "y": 1, "rows": ["z"]},
    }
    result = service.generate(_spec("thing", dot))
    img, expected = load_image(result.texture_paths[0]), painted()
    expected[9, 9] = (255, 0, 255, 255)
    np.testing.assert_array_equal(img, expected)
    assert result.model_path is not None
    written = json.loads(result.model_path.read_text())
    assert {key for key in original if written[key] != original[key]} == {"textures"}
    assert written["textures"][0]["name"] == "thing.png"


def test_the_saved_spec_works_without_the_import(service: TextureService, tmp_path: Path) -> None:
    service.import_model(_file(tmp_path), "thing")
    first = service.generate(_spec("thing"))
    folder = first.texture_paths[0].parent
    before = first.texture_paths[0].read_bytes()
    for path in (folder.parent / "_models").iterdir():
        path.unlink()
    saved = TextureSpec.model_validate_json((folder / "again.spec.json").read_text())
    again = service.generate(saved)
    assert again.texture_paths[0].read_bytes() == before
    assert "MODEL_SOURCE_MISSING" in {issue.code for issue in again.report.issues}
    assert again.model_path is not None
    assert "animations" not in json.loads(again.model_path.read_text())


def test_models_lists_the_imported_ones(service: TextureService, tmp_path: Path) -> None:
    service.import_model(_file(tmp_path), "thing", parts=("head_horn",))
    assert [info.name for info in service.models()][-1] == "thing"
    (info,) = service.models("thing")
    assert [part.name for part in info.parts] == ["head_horn"]
    assert (info.width, info.height) == (16, 16)
    result = service.generate(_spec("thing"))
    assert result.model_path is not None
    assert len(json.loads(result.model_path.read_text())["elements"]) == 1


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        ("not json", "thing", "is not a Blockbench project"),
        ("{}", "thing", "is not a Blockbench project"),
        ("{}", "zombie", "one of the game's models"),
        ("{}", "Bad Name", "snake_case"),
        (None, "thing", "model not found"),
    ],
)
def test_mistakes_are_explained(
    service: TextureService, tmp_path: Path, content: str | None, name: str, message: str
) -> None:
    path = tmp_path / "x.bbmodel"
    if content is not None:
        path.write_text(content)
    with pytest.raises(SpecError, match=message):
        service.import_model(path, name)


def test_an_unknown_model_lists_the_known_ones(service: TextureService, tmp_path: Path) -> None:
    service.import_model(_file(tmp_path), "thing")
    with pytest.raises(SpecError, match="zombie, or an imported one: thing"):
        service.generate(_spec("other"))
