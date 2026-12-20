"""SPEC-021 CA4: the Blockbench project."""

import base64
import json

from helpers.custom_model import crab_model
from texture_gen.core.model import get_model, pack_uvs, to_bbmodel
from texture_gen.domain.model import ModelSpec

PNG = b"\x89PNG\r\n\x1a\nfake"


def test_creeper_project() -> None:
    model = get_model("creeper").model
    project = to_bbmodel(model, PNG, "frost_creeper")
    assert project["meta"] == {
        "format_version": "5.0",
        "model_format": "modded_entity",
        "box_uv": True,
    }
    assert project["resolution"] == {"width": 64, "height": 32}
    assert len(project["elements"]) == 6
    assert [group["name"] for group in project["outliner"]] == [p.name for p in model.parts]
    head = project["elements"][0]
    assert head["uv_offset"] == [0, 0]
    assert head["from"] == [-4.0, 18.0, -4.0]
    assert head["to"] == [4.0, 26.0, 4.0]
    assert head["faces"]["north"]["uv"] == [8, 8, 16, 16]
    source = project["textures"][0]["source"]
    assert base64.b64decode(source.removeprefix("data:image/png;base64,")) == PNG


def test_one_element_per_box_and_stable_json() -> None:
    model = pack_uvs(ModelSpec.model_validate(crab_model()))
    project = to_bbmodel(model, PNG, "ruby_crab")
    boxes = sum(len(part.cubes) for part in model.parts)
    assert len(project["elements"]) == boxes
    eyes = next(group for group in project["outliner"] if group["name"] == "eyes")
    assert len(eyes["children"]) == 2
    ids = [element["uuid"] for element in project["elements"]]
    assert len(set(ids)) == len(ids)
    again = to_bbmodel(model, PNG, "ruby_crab")
    assert json.dumps(project, sort_keys=True) == json.dumps(again, sort_keys=True)
    uvs = [element["uv_offset"] for element in project["elements"]]
    assert uvs == [list(c.layout) for part in model.parts for c in part.cubes]
