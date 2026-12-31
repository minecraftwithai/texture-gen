"""SPEC-039: worn armor, from the pieces of the model to the files of the mod."""

import json
import os
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from conftest import GoldenCheck
from texture_gen.application import TextureService
from texture_gen.core.model import GECKOLIB_BONES, get_model
from texture_gen.core.model.armor import worn_parts
from texture_gen.core.model.geometry import cube_corners
from texture_gen.core.model.uv import part_mask, uv_mask
from texture_gen.core.preview.figure import mannequin
from texture_gen.domain.model import CubeFace
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameTarget

GAME = Path(os.environ.get("TEXGEN_TEST_1_20_1", "/nonexistent"))
LEGEND = {"k": "#2a0f0c", "d": "#5e1b12", "m": "#8f2d18", "l": "#c4501f"}


def _coat(part: str, tones: str = "kdml", **more: Any) -> dict[str, Any]:
    return {"part": part, "shape": {"type": "coat", "pattern": "gradient", "tones": tones, **more}}


def _armor(layer: str, *layers: dict[str, Any], **more: Any) -> dict[str, Any]:
    model: Any = f"armor_{layer}"
    if "parts" in more:
        model = {"parts": more.pop("parts")}
    return {
        "name": f"salamander_{layer}",
        "kind": "entity",
        "mode": "compose",
        "compose": {"model": model, "legend": LEGEND, "layers": list(layers)},
        "armor": {"material": "salamander", "layer": layer, **more},
    }


OUTER = _armor(
    "outer",
    _coat("helmet"),
    _coat("chestplate"),
    _coat("right_sleeve", area={"y": [0.5, 1]}),
    _coat("right_boot", area={"y": [0, 0.5]}),
)
LEGS = _armor("leggings", _coat("belt", area={"y": [0, 0.4]}), _coat("right_legging"))


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out", target=GameTarget(version="1.20.1", loader="forge"))


@pytest.fixture
def mod(tmp_path: Path) -> Path:
    (tmp_path / "mod/src/main/resources").mkdir(parents=True)
    return tmp_path / "mod"


def _make(service: TextureService, data: dict[str, Any]) -> Any:
    return service.generate(TextureSpec.model_validate(data))


def _export(service: TextureService, name: str, mod: Path) -> tuple[set[str], list[str]]:
    notes = service.export_texture(name, ExportSpec(modid="magi", root=mod)).notes
    assets = mod / "src/main/resources/assets/magi"
    files = {str(p.relative_to(assets)) for p in assets.rglob("*") if p.is_file()}
    return files, list(notes)


def _pixels(path: Path) -> Any:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))


# --- CA1 -------------------------------------------------------------------------------------
@pytest.mark.skipif(not GAME.is_file(), reason="needs TEXGEN_TEST_1_20_1, the game's jar")
@pytest.mark.parametrize("material", ["iron", "diamond"])
@pytest.mark.parametrize(("number", "model"), [(1, "armor_outer"), (2, "armor_leggings")])
def test_the_game_armor_falls_on_the_pieces(material: str, number: int, model: str) -> None:
    with zipfile.ZipFile(GAME) as jar:
        data = jar.read(f"assets/minecraft/textures/models/armor/{material}_layer_{number}.png")
    img = np.asarray(Image.open(BytesIO(data)).convert("RGBA"))
    boxes = get_model(model).model
    assert img.shape[:2] == boxes.atlas
    assert not ((img[..., 3] > 0) & ~uv_mask(boxes)).any()


def test_the_pieces_are_where_the_game_has_them() -> None:
    outer, legs = get_model("armor_outer").model, get_model("armor_leggings").model
    uv = {part.name: part.cubes[0].uv for part in (*outer.parts, *legs.parts)}
    assert uv == {
        "helmet": (0, 0),
        "helmet_outer": (32, 0),
        "chestplate": (16, 16),
        "right_sleeve": (40, 16),
        "left_sleeve": (40, 16),
        "right_boot": (0, 16),
        "left_boot": (0, 16),
        "belt": (16, 16),
        "right_legging": (0, 16),
        "left_legging": (0, 16),
    }


# --- CA2 -------------------------------------------------------------------------------------
def test_one_piece_alone(service: TextureService) -> None:
    img = _pixels(_make(service, _armor("outer", _coat("chestplate"))).texture_paths[0])
    chest = part_mask(get_model("armor_outer").model.part("chestplate"), 32, 64)
    assert (img[..., 3] > 0).any()
    assert not ((img[..., 3] > 0) & ~chest).any()


# --- CA3 -------------------------------------------------------------------------------------
def _span(model: Any, name: str) -> tuple[Any, Any]:
    cube = model.part(name).cubes[0]
    corners = cube_corners(cube)
    low, high = corners.min(axis=0), corners.max(axis=0)
    return low, high


@pytest.mark.parametrize("slim", [False, True])
def test_the_gap_around_the_body(slim: bool) -> None:
    _, body = mannequin(slim=slim)
    outer = worn_parts(get_model("armor_outer").model, slim=slim)
    legs = worn_parts(get_model("armor_leggings").model, slim=slim)
    assert outer is not None
    assert legs is not None
    pairs = [
        (outer, "helmet", "head", 1.0),
        (outer, "chestplate", "body", 1.0),
        (outer, "right_boot", "right_leg", 0.9),
        (legs, "belt", "body", 0.5),
        (legs, "right_legging", "right_leg", 0.4),
    ]
    for model, piece, limb, gap in pairs:
        (low, high), (a, b) = _span(model, piece), _span(body, limb)
        np.testing.assert_allclose(a - low, gap)
        np.testing.assert_allclose(high - b, gap)
    for side in ("right", "left"):
        (low, high), (a, b) = _span(outer, f"{side}_sleeve"), _span(body, f"{side}_arm")
        assert (high - low)[0] == 6
        assert (b - a)[0] == (3 if slim else 4)
        np.testing.assert_allclose((a - low)[1:], 1)
        assert min((a - low)[0], (high - b)[0]) == pytest.approx(1)


def test_boots_as_tall_as_the_leg_are_told(service: TextureService) -> None:
    result = _make(service, _armor("outer", _coat("right_boot")))
    (issue,) = [i for i in result.report.issues if i.code == "ARMOR_ROWS"]
    assert "boots painted 12 pixels high; the game's own: 6" in issue.message
    assert "ARMOR_ROWS" not in {i.code for i in _make(service, OUTER).report.issues}


def test_the_preview_joins_both_layers(service: TextureService) -> None:
    alone = _pixels(_make(service, OUTER).preview_paths[0])
    _make(service, LEGS)
    both = _pixels(_make(service, OUTER).preview_paths[0])
    assert alone.shape == both.shape
    assert (alone != both).any()


def test_golden_worn(service: TextureService, golden: GoldenCheck) -> None:
    _make(service, LEGS)
    golden("preview/armor_worn", _pixels(_make(service, OUTER).preview_paths[0]))


# --- CA4 -------------------------------------------------------------------------------------
def test_the_files_of_1_20_1(service: TextureService, mod: Path) -> None:
    _make(service, OUTER)
    _make(service, LEGS)
    _export(service, "salamander_outer", mod)
    files, notes = _export(service, "salamander_leggings", mod)
    folder = "textures/models/armor/salamander_layer_"
    assert files == {f"{folder}1.png", f"{folder}2.png"}
    assert any("'magi:salamander'" in note for note in notes)


@pytest.mark.parametrize(
    ("version", "folder"), [("1.21.2", "models/equipment"), ("1.21.4", "equipment")]
)
def test_the_files_of_newer_versions(tmp_path: Path, mod: Path, version: str, folder: str) -> None:
    service = TextureService(tmp_path / "out", target=GameTarget(version=version))
    _make(service, OUTER)
    _make(service, LEGS)
    _export(service, "salamander_outer", mod)
    files, _ = _export(service, "salamander_leggings", mod)
    textures = "textures/entity/equipment/humanoid"
    assert files == {
        f"{textures}/salamander.png",
        f"{textures}_leggings/salamander.png",
        f"{folder}/salamander.json",
    }
    path = mod / f"src/main/resources/assets/magi/{folder}/salamander.json"
    layer = [{"texture": "magi:salamander"}]
    assert json.loads(path.read_text()) == {
        "layers": {"humanoid": layer, "humanoid_leggings": layer}
    }


# --- CA5 -------------------------------------------------------------------------------------
def test_recolor_an_armor_of_the_game(tmp_path: Path) -> None:
    jar = tmp_path / "mc/versions/1.20.1/1.20.1.jar"
    jar.parent.mkdir(parents=True)
    img = np.zeros((32, 64, 4), dtype=np.uint8)
    img[8:12, 0:32] = (40, 180, 170, 255)
    img[8, 0:32] = (90, 230, 220, 255)
    raw = BytesIO()
    Image.fromarray(img).save(raw, "PNG")
    with zipfile.ZipFile(jar, "w") as out:
        name = "assets/minecraft/textures/models/armor/diamond_layer_1.png"
        out.writestr(name, raw.getvalue())
    (jar.parent / "1.20.1.json").write_text(
        json.dumps({"id": "1.20.1", "type": "release", "releaseTime": "2023-06-12T00:00:00+00:00"})
    )
    from texture_gen.infra.vanilla import VanillaLibrary  # noqa: PLC0415

    library = VanillaLibrary(tmp_path / "mc", tmp_path / "cache")
    service = TextureService(tmp_path / "out", vanilla=library, target=GameTarget(version="1.20.1"))
    assert service.vanilla_textures(kind="entity").textures == ("models/armor/diamond_layer_1",)
    texture = {"texture": "models/armor/diamond_layer_1", "recolor": [{"to": "#c8503a"}]}
    data = {"name": "ruby", "kind": "entity", "mode": "vanilla", "vanilla": texture}
    result = _make(service, data | {"armor": {"material": "ruby", "layer": "outer"}})
    made = _pixels(result.texture_paths[0])
    np.testing.assert_array_equal(made[..., 3], img[..., 3])
    assert made[10, 4, 0] > made[10, 4, 1]
    assert made[8, 4].sum() > made[10, 4].sum()


# --- CA6 -------------------------------------------------------------------------------------
HORNS = [
    {
        "name": "horn",
        "parent": "helmet",
        "at": [3, 7, -2],
        "mirror_as": "left_horn",
        "cubes": [{"origin": [-1, 0, -1], "size": [2, 6, 2]}],
    }
]


def test_new_parts_on_the_armor(service: TextureService, mod: Path) -> None:
    result = _make(service, _armor("full", _coat("helmet"), _coat("horn"), parts=HORNS))
    project = json.loads(result.model_path.read_text())
    groups = {group["name"]: group for group in project["outliner"]}
    assert set(groups) == set(GECKOLIB_BONES.values())
    held = {c["name"] for c in groups["armorHead"]["children"] if isinstance(c, dict)}
    assert held == {"helmet_outer", "horn", "left_horn"}
    saved = TextureSpec.model_validate_json(
        result.texture_paths[0].with_name("salamander_full.spec.json").read_text()
    )
    before = result.texture_paths[0].read_bytes()
    assert service.generate(saved).texture_paths[0].read_bytes() == before
    files, notes = _export(service, "salamander_full", mod)
    assert files == {"textures/item/armor/salamander.png"}
    assert any("anima3d" in note for note in notes)


def test_a_new_part_takes_the_place_of_a_piece(service: TextureService) -> None:
    cube = {"origin": [2, 12, -3], "size": [6, 12, 6]}
    sleeve = {"name": "right_sleeve", "pivot": [5, 22, 0], "cubes": [cube]}
    result = _make(service, _armor("full", _coat("right_sleeve"), parts=[sleeve]))
    model = result.report.spec.compose.model
    assert model.part("right_sleeve").cubes[0].size == (6, 12, 6)
    left = model.part("left_sleeve")
    assert left.texture_from is None
    assert left.cubes[0].uv != model.part("right_sleeve").cubes[0].uv


# --- the spec --------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({**OUTER, "armor": None}, "add 'armor'"),
        ({**OUTER, "armor": {"material": "a", "layer": "leggings"}}, "'armor_leggings'"),
        (_armor("outer", _coat("horn"), parts=HORNS), "layer='full'"),
        ({**OUTER, "kind": "item"}, "kind='entity'"),
    ],
)
def test_armor_that_does_not_fit(data: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        TextureSpec.model_validate(data)


def test_front_of_the_helmet_is_the_face() -> None:
    from texture_gen.core.model.uv import face_rects  # noqa: PLC0415

    cube = get_model("armor_outer").model.part("helmet").cubes[0]
    assert face_rects(cube)[CubeFace.FRONT] == (8, 8, 8, 8)
