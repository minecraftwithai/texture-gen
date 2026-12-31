"""SPEC-037 and SPEC-038: blocks with boxes, states and plants, from the spec to the mod."""

import json
import os
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from conftest import GoldenCheck
from helpers.block import altar, plant, stage
from texture_gen.application import TextureService
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameTarget
from texture_gen.errors import SpecError

ID = "magi"
FORGE = GameTarget(version="1.20.1", loader="forge")
GAME = Path(os.environ.get("TEXGEN_TEST_1_20_1", "/nonexistent"))
LIT = {"layers": [{"part": "column", "material": "gold"}]}


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out", target=FORGE)


@pytest.fixture
def mod(tmp_path: Path) -> Path:
    (tmp_path / "mod/src/main/resources").mkdir(parents=True)
    return tmp_path / "mod"


def _make(service: TextureService, data: dict[str, Any]) -> Any:
    return service.generate(TextureSpec.model_validate(data))


def _export(service: TextureService, name: str, mod: Path) -> tuple[dict[str, Any], list[str]]:
    notes = service.export_texture(name, ExportSpec(modid=ID, root=mod, overwrite=True)).notes
    assets = mod / "src/main/resources/assets" / ID
    files = {
        str(p.relative_to(assets)): json.loads(p.read_text()) if p.suffix == ".json" else p
        for p in assets.rglob("*")
        if p.is_file()
    }
    return files, list(notes)


def _pixels(path: Path) -> Any:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))


def _codes(result: Any) -> set[str]:
    return {issue.code for issue in result.report.issues}


# --- SPEC-037 CA3, CA4 -----------------------------------------------------------------------
def test_states_share_the_boxes(service: TextureService, mod: Path) -> None:
    _make(service, altar(block={"placement": "facing", "states": {"lit=true": LIT}}))
    files, notes = _export(service, "altar", mod)
    variants = files["blockstates/altar.json"]["variants"]
    assert len(variants) == 8
    assert variants["facing=east,lit=true"] == {"model": f"{ID}:block/altar_lit", "y": 90}
    assert variants["facing=north,lit=false"] == {"model": f"{ID}:block/altar"}
    assert files["models/block/altar_lit.json"] == {
        "parent": f"{ID}:block/altar",
        "textures": {"texture": f"{ID}:block/altar_lit"},
    }
    main = files["models/block/altar.json"]
    assert main["textures"] == {
        "texture": f"{ID}:block/altar",
        "particle": f"{ID}:block/altar_particle",
    }
    for texture in ("altar", "altar_lit", "altar_particle"):
        assert f"textures/block/{texture}.png" in files
    lit, plain = (_pixels(files[f"textures/block/altar{end}.png"]) for end in ("_lit", ""))
    assert 0 < (lit != plain).any(axis=-1).sum() < (plain[..., 3] > 0).sum()
    assert files["models/item/altar.json"] == {"parent": f"{ID}:block/altar"}
    assert any("'lit': false, true" in note for note in notes)


def test_a_state_with_other_boxes(service: TextureService, mod: Path) -> None:
    rubble = {"parts": [{"name": "heap", "cubes": [{"origin": [2, 0, 2], "size": [12, 3, 12]}]}]}
    look = {"model": rubble, "layers": [{"part": "heap", "material": "stone"}]}
    _make(service, altar(block={"states": {"broken=true": look}}))
    files, _ = _export(service, "altar", mod)
    assert len(files["models/block/altar_broken.json"]["elements"]) == 1
    assert len(files["models/block/altar.json"]["elements"]) == 2


def test_a_cube_that_lights_up(service: TextureService, mod: Path) -> None:
    faces = {"all": [{"material": "a"}], "front": [{"material": "a"}]}
    compose = {
        "materials": {"a": {"color": "#7a7a7a"}, "b": {"color": "#e0a030"}},
        "faces": faces,
    }
    lit = {"faces": {"front": [{"material": "b", "shape": {"type": "rect", "width": 4}}]}}
    lit["faces"]["front"][0]["shape"] |= {"x": 6, "y": 6, "height": 4}
    data = {"name": "oven", "kind": "block", "mode": "compose", "compose": compose}
    _make(service, {**data, "block": {"states": {"lit=true": lit}}})
    files, _ = _export(service, "oven", mod)
    assert files["models/block/oven_lit.json"]["textures"]["front"] == f"{ID}:block/oven_lit_front"
    assert files["blockstates/oven.json"]["variants"]["facing=west,lit=true"]["y"] == 270


# --- SPEC-037 CA5 ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("char", "render"), [(None, None), (".", "minecraft:cutout"), ("t", "minecraft:translucent")]
)
def test_the_render_type_follows_the_pixels(
    tmp_path: Path, mod: Path, char: str | None, render: str | None
) -> None:
    layers: list[dict[str, Any]] = [{"material": "stone"}]
    if char == ".":
        hole = {"type": "rect", "x": 0, "y": 0, "width": 2, "height": 2}
        layers.append({"part": "column", "face": "front", "shape": hole, "erase": True})
    elif char:
        layers.append({"part": "column", "face": "front", "shape": {"type": "grid", "rows": ["t"]}})
    for loader in ("forge", "fabric"):
        target = GameTarget(version="1.20.1", loader=loader)
        service = TextureService(tmp_path / loader, target=target)
        _make(service, altar(layers=layers))
        files, notes = _export(service, "altar", mod)
        found = files["models/block/altar.json"].get("render_type")
        assert found == (render if loader == "forge" else None)
        told = any("BlockRenderLayerMap" in note for note in notes)
        assert told is (render is not None and loader == "fabric")


# --- SPEC-037 CA6 ----------------------------------------------------------------------------
def test_a_box_too_far_away(service: TextureService) -> None:
    parts = [{"name": "spire", "cubes": [{"origin": [0, 0, 0], "size": [4, 40, 4]}]}]
    with pytest.raises(SpecError, match=r"'spire'.*between -16 and 32"):
        _make(service, altar(parts))


def test_leaving_the_block_is_told(service: TextureService) -> None:
    parts = [{"name": "wide", "cubes": [{"origin": [-4, 0, 0], "size": [24, 4, 8]}]}]
    (issue,) = [i for i in _make(service, altar(parts)).report.issues if "OVERHANG" in i.code]
    assert "[-4, 0, 0] to [20, 4, 8]" in issue.message


def test_the_angles_of_the_version_apply(service: TextureService) -> None:
    parts = [
        {"name": "p", "rotation": [0, 30, 0], "cubes": [{"origin": [4, 0, 4], "size": [8] * 3}]}
    ]
    result = _make(service, altar(parts))
    assert "ANGLE_LIMITED" in _codes(result)
    model = json.loads(result.block_model_paths[""].read_text())
    assert model["elements"][0]["rotation"]["angle"] == 22.5


def test_a_patch_shows_in_every_state(service: TextureService) -> None:
    result = _make(service, altar(block={"states": {"lit=true": LIT}}))
    img = _pixels(result.texture_paths[0])
    y, x = (int(value[0]) for value in np.nonzero(img[..., 3]))
    edit = PixelEdit.model_validate({"x": x, "y": y, "color": "#ff0000"})
    patched = service.patch(result.texture_paths[0], [edit])
    for path in patched.texture_paths[:2]:
        assert _pixels(path)[y, x].tolist() == [255, 0, 0, 255]


def test_golden_altar(service: TextureService, golden: GoldenCheck) -> None:
    result = _make(service, altar(block={"states": {"lit=true": LIT}}))
    golden("preview/altar_states", _pixels(result.preview_paths[0]))


# --- SPEC-038 CA1 ----------------------------------------------------------------------------
def test_a_flower_has_the_files_of_the_poppy(tmp_path: Path, mod: Path) -> None:
    service = TextureService(tmp_path / "out", target=GameTarget(version="1.20.1"))
    _make(service, plant())
    files, _ = _export(service, "reed", mod)
    own = {
        "blockstates/reed.json": {"variants": {"": {"model": "minecraft:block/reed"}}},
        "models/block/reed.json": {
            "parent": "minecraft:block/cross",
            "textures": {"cross": "minecraft:block/reed"},
        },
        "models/item/reed.json": {
            "parent": "minecraft:item/generated",
            "textures": {"layer0": "minecraft:block/reed"},
        },
    }
    for name, expected in own.items():
        text = json.dumps(files[name]).replace(f"{ID}:", "minecraft:")
        assert json.loads(text) == expected
    if GAME.is_file():
        with zipfile.ZipFile(GAME) as jar:
            for name, expected in own.items():
                poppy = f"assets/minecraft/{name.replace('reed', 'poppy')}"
                text = json.dumps(expected).replace("reed", "poppy")
                assert json.loads(jar.read(poppy)) == json.loads(text)


# --- SPEC-038 CA2, CA3 -----------------------------------------------------------------------
def test_a_crop_that_grows(service: TextureService, mod: Path) -> None:
    stages = [stage(n) for n in (3, 6, 9, 12)]
    _make(service, plant("crop", stages=stages, ages=[0, 2, 4, 7], icon="reed_seeds"))
    files, notes = _export(service, "reed", mod)
    variants = files["blockstates/reed.json"]["variants"]
    shown = [variants[f"age={age}"]["model"][-1] for age in range(8)]
    assert "".join(shown) == "00112223"
    assert files["models/block/reed_stage2.json"] == {
        "render_type": "minecraft:cutout",
        "parent": "minecraft:block/crop",
        "textures": {"crop": f"{ID}:block/reed_stage2"},
    }
    assert "textures/block/reed.png" not in files
    layer = files["models/item/reed.json"]["textures"]["layer0"]
    assert layer == f"{ID}:item/reed_seeds"
    assert any("from 0 to 7" in note for note in notes)
    assert any("'reed_seeds' too" in note for note in notes)


def test_eight_stages_and_a_tall_plant(service: TextureService, mod: Path) -> None:
    stages = [stage(2 * n + 2, 4 if n > 5 else None) for n in range(8)]
    _make(service, plant("crop", stages=stages))
    variants = _export(service, "reed", mod)[0]["blockstates/reed.json"]["variants"]
    assert len(variants) == 16
    assert variants["age=0,half=upper"] == {"model": "minecraft:block/air"}
    assert variants["age=7,half=upper"] == {"model": f"{ID}:block/reed_stage7_upper"}
    assert variants["age=7,half=lower"] == {"model": f"{ID}:block/reed_stage7"}


def test_the_two_halves_must_meet(service: TextureService) -> None:
    good = _make(service, plant(height=16, upper=stage(8)["layers"]))
    assert "PLANT_SEAM" not in _codes(good)
    aside = {"shape": {"type": "grid", "x": 1, "y": 8, "rows": ["g"] * 8}}
    (issue,) = [
        i
        for i in _make(service, plant(height=16, upper=[aside])).report.issues
        if i.code == "PLANT_SEAM"
    ]
    assert "columns 1, 7, 8, 9" in issue.message
    assert "PLANT_SEAM" in _codes(_make(service, plant(height=4, upper=stage(8)["layers"])))


# --- SPEC-038 CA4 ----------------------------------------------------------------------------
def test_a_plant_is_not_a_wall(service: TextureService) -> None:
    result = _make(service, plant(height=10))
    img = _pixels(result.texture_paths[0])
    assert (img[..., 3] > 0).sum() == 30
    assert _codes(result) <= {"LOW_CONTRAST"}  # it has one color
    floating = plant()
    floating["compose"]["layers"][0]["shape"]["y"] = 2
    issues = {i.code: i.message for i in _make(service, floating).report.issues}
    assert "4 pixel" in issues["PLANT_FLOATS"]


# --- SPEC-038 CA5 ----------------------------------------------------------------------------
def test_pot_lying_and_hanging(service: TextureService, mod: Path) -> None:
    _make(service, plant(potted=True))
    files, _ = _export(service, "reed", mod)
    pot = files["models/block/potted_reed.json"]
    assert pot["textures"] == {"plant": f"{ID}:block/reed"}
    assert files["blockstates/potted_reed.json"]["variants"][""]["model"].endswith("potted_reed")
    _make(service, plant("flat", 16) | {"name": "pad"})
    files, _ = _export(service, "pad", mod)
    (element,) = files["models/block/pad.json"]["elements"]
    assert set(element["faces"]) == {"up", "down"}
    assert files["models/block/pad.json"]["textures"]["texture"] == f"{ID}:block/pad"
    _make(service, plant("wall", 16) | {"name": "vine"})
    files, _ = _export(service, "vine", mod)
    assert len(files["blockstates/vine.json"]["variants"]) == 4
    assert set(files["models/block/vine.json"]["elements"][0]["faces"]) == {"north", "south"}


@pytest.mark.parametrize("name", ["flower", "crop", "tall"])
def test_golden_plants(service: TextureService, golden: GoldenCheck, name: str) -> None:
    data = {
        "flower": plant(),
        "crop": plant("crop", stages=[stage(n) for n in (3, 7, 12)]),
        "tall": plant(height=16, upper=stage(8)["layers"]),
    }[name]
    golden(f"preview/plant_{name}", _pixels(_make(service, data).preview_paths[0]))
