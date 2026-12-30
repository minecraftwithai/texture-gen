"""SPEC-010: textures written into a mod's assets, in the format of the game's own files."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpers.custom_model import crab
from helpers.grid import grid_gem
from texture_gen.application import TextureService
from texture_gen.domain.export import ExportResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.errors import ExportError, SpecError
from texture_gen.infra.exporter import files as files_module

ID = "ogremod"
STONE = {"materials": {"a": {"color": "#7a7a7a"}, "b": {"color": "#4a4a4a"}}}
GLASS = {"legend": {"g": "#8040c080"}, "layers": [{"shape": {"type": "grid", "rows": ["g"]}}]}


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out")


@pytest.fixture
def mod(tmp_path: Path) -> Path:
    """An empty Fabric project."""
    resources = tmp_path / "mod/src/main/resources"
    resources.mkdir(parents=True)
    return tmp_path / "mod"


def _make(service: TextureService, data: dict[str, Any]) -> None:
    service.generate(TextureSpec.model_validate(data))


def _block(name: str, *faces: str) -> dict[str, Any]:
    if not faces:
        compose: dict[str, Any] = {**STONE, "layers": [{"material": "a"}]}
    else:
        compose = {**STONE, "faces": {face: [{"material": "a"}] for face in faces}}
    return {"name": name, "kind": "block", "mode": "compose", "compose": compose}


def _export(service: TextureService, name: str, mod: Path, **options: Any) -> ExportResult:
    return service.export_texture(name, ExportSpec(modid=ID, root=mod, **options))


def _assets(mod: Path) -> Path:
    return mod / "src/main/resources/assets" / ID


def _tree(mod: Path) -> dict[str, Any]:
    """Every file of the mod by its path in the assets; the JSON ones already read."""
    assets = _assets(mod)
    return {
        str(path.relative_to(assets)): (
            json.loads(path.read_text()) if path.suffix in (".json", ".mcmeta") else "png"
        )
        for path in sorted(assets.rglob("*"))
        if path.is_file()
    }


def _flat(name: str) -> dict[str, Any]:
    return {"model": {"type": "minecraft:model", "model": f"{ID}:{name}"}}


# --- CA1, CA2 --------------------------------------------------------------------------------
def test_an_item(service: TextureService, mod: Path) -> None:
    _make(service, grid_gem(name="cyan_gem"))
    result = _export(service, "cyan_gem", mod)
    assert _tree(mod) == {
        "items/cyan_gem.json": _flat("item/cyan_gem"),
        "lang/en_us.json": {f"item.{ID}.cyan_gem": "Cyan Gem"},
        "models/item/cyan_gem.json": {
            "parent": "minecraft:item/generated",
            "textures": {"layer0": f"{ID}:item/cyan_gem"},
        },
        "textures/item/cyan_gem.png": "png",
    }
    assert len(result.created) == 4
    assert any("register the item" in note for note in result.notes)
    text = (_assets(mod) / "items/cyan_gem.json").read_text()
    assert text.startswith('{\n  "model": {\n    "type"')
    assert text.endswith("}\n")


def test_a_tool_takes_its_pose_in_both_hands(service: TextureService, mod: Path) -> None:
    pose = {"rotation": [0, -90, 35], "translation": [0, 3.5, 1], "scale": 1.6}
    _make(service, grid_gem(name="staff", in_hand={"thirdperson": pose}))
    _export(service, "staff", mod)
    model = _tree(mod)["models/item/staff.json"]
    assert model["parent"] == "minecraft:item/handheld"
    shared = {"translation": [0, 3.5, 1], "scale": [1.6, 1.6, 1.6]}
    assert model["display"] == {
        "thirdperson_righthand": {"rotation": [0, -90, 35], **shared},
        "thirdperson_lefthand": {"rotation": [0, 90, -35], **shared},
    }


def test_a_block(service: TextureService, mod: Path) -> None:
    _make(service, _block("ruby_ore"))
    _export(service, "ruby_ore", mod, display_name="Minério de Rubi")
    assert _tree(mod) == {
        "blockstates/ruby_ore.json": {"variants": {"": {"model": f"{ID}:block/ruby_ore"}}},
        "items/ruby_ore.json": _flat("block/ruby_ore"),
        "lang/en_us.json": {f"block.{ID}.ruby_ore": "Minério de Rubi"},
        "models/block/ruby_ore.json": {
            "parent": "minecraft:block/cube_all",
            "textures": {"all": f"{ID}:block/ruby_ore"},
        },
        "textures/block/ruby_ore.png": "png",
    }
    assert "Minério" in (_assets(mod) / "lang/en_us.json").read_text(encoding="utf-8")


# --- CA7 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("faces", "parent", "textures"),
    [
        (("top", "side"), "cube_column", {"end": "_top", "side": "_side"}),
        (
            ("top", "side", "bottom"),
            "cube_bottom_top",
            {"top": "_top", "bottom": "_bottom", "side": "_side"},
        ),
        (("all", "top"), "cube_bottom_top", {"top": "_top", "bottom": "", "side": ""}),
        (
            ("top", "side", "front"),
            "orientable",
            {"top": "_top", "front": "_front", "side": "_side"},
        ),
        (
            ("all", "front", "top"),
            "orientable_with_bottom",
            {"top": "_top", "front": "_front", "side": "", "bottom": ""},
        ),
        (
            ("all", "back"),
            "cube",
            dict.fromkeys(("particle", "up", "down", "north", "east", "west"), "")
            | {"south": "_back"},
        ),
    ],
)
def test_blocks_with_faces(
    service: TextureService,
    mod: Path,
    faces: tuple[str, ...],
    parent: str,
    textures: dict[str, str],
) -> None:
    _make(service, _block("thing", *faces))
    _export(service, "thing", mod)
    assert _tree(mod)["models/block/thing.json"] == {
        "parent": f"minecraft:block/{parent}",
        "textures": {key: f"{ID}:block/thing{end}" for key, end in textures.items()},
    }


def test_a_furnace_turns_like_the_one_of_the_game(service: TextureService, mod: Path) -> None:
    _make(service, _block("oven", "top", "side", "front"))
    result = _export(service, "oven", mod)
    model = {"model": f"{ID}:block/oven"}
    assert _tree(mod)["blockstates/oven.json"]["variants"] == {
        "facing=east": {**model, "y": 90},
        "facing=north": model,
        "facing=south": {**model, "y": 180},
        "facing=west": {**model, "y": 270},
    }
    assert any("'facing'" in note for note in result.notes)


def test_a_log_lies_like_the_ones_of_the_game(service: TextureService, mod: Path) -> None:
    _make(service, _block("palm_log", "top", "side"))
    assert any("block_state='axis'" in n for n in _export(service, "palm_log", mod).notes)
    _export(service, "palm_log", mod, block_state="axis", overwrite=True)
    tree = _tree(mod)
    lying = f"{ID}:block/palm_log_horizontal"
    assert tree["blockstates/palm_log.json"]["variants"] == {
        "axis=x": {"model": lying, "x": 90, "y": 90},
        "axis=y": {"model": f"{ID}:block/palm_log"},
        "axis=z": {"model": lying, "x": 90},
    }
    own = tree["models/block/palm_log.json"]
    flat = tree["models/block/palm_log_horizontal.json"]
    assert flat == {**own, "parent": "minecraft:block/cube_column_horizontal"}


@pytest.mark.parametrize(("state", "message"), [("axis", "'top' and 'side'"), ("facing", "front")])
def test_a_state_that_does_not_fit(
    service: TextureService, mod: Path, state: str, message: str
) -> None:
    _make(service, _block("ruby_ore"))
    with pytest.raises(ExportError, match=message):
        _export(service, "ruby_ore", mod, block_state=state)
    assert not _assets(mod).exists()


def test_an_animated_texture_takes_its_timing(service: TextureService, mod: Path) -> None:
    data = _block("lava_rock")
    moving = {"effects": [{"type": "pulse"}], "count": 4, "frametime": 3}
    _make(service, {**data, "animation": moving})
    _export(service, "lava_rock", mod)
    assert _tree(mod)["textures/block/lava_rock.png.mcmeta"]["animation"]["frametime"] == 3
    _make(service, data)
    notes = _export(service, "lava_rock", mod, overwrite=True).notes
    assert any("lava_rock.png.mcmeta was left by an animated version" in note for note in notes)


def test_glass_needs_help_from_the_code(service: TextureService, mod: Path) -> None:
    _make(service, {"name": "pane", "kind": "block", "mode": "compose", "compose": GLASS})
    assert any("noOcclusion" in note for note in _export(service, "pane", mod).notes)


def test_a_mob_only_takes_its_texture(service: TextureService, mod: Path) -> None:
    _make(service, crab())
    result = _export(service, "ruby_crab", mod)
    assert _tree(mod) == {
        "lang/en_us.json": {f"entity.{ID}.ruby_crab": "Ruby Crab"},
        "textures/entity/ruby_crab.png": "png",
    }
    assert any("ruby_crab.bbmodel" in note for note in result.notes)


HELD = {
    "name": "mallet_in_hand",
    "kind": "item",
    "mode": "compose",
    "compose": {
        "model": {"parts": [{"name": "a", "cubes": [{"origin": [0, 0, 0], "size": [2, 9, 2]}]}]},
        "materials": {"wood": {"color": "#6b4423"}},
        "layers": [{"material": "wood", "part": "a"}],
    },
}


@pytest.mark.parametrize("icon_first", [True, False])
def test_a_3d_item_with_its_icon(service: TextureService, mod: Path, icon_first: bool) -> None:
    _make(service, grid_gem(name="mallet", in_hand="handheld"))
    _make(service, {**HELD, "in_hand": {"icon": "mallet"}})
    names = ["mallet", "mallet_in_hand"]
    results = [_export(service, name, mod) for name in (names if icon_first else names[::-1])]
    assert not [path for result in results for path in result.skipped]
    tree = _tree(mod)
    assert {name for name in tree if name.startswith("items/")} == {"items/mallet.json"}
    assert tree["items/mallet.json"] == {
        "model": {
            "type": "minecraft:select",
            "property": "minecraft:display_context",
            "cases": [
                {
                    "when": ["gui", "ground", "fixed", "on_shelf"],
                    "model": {"type": "minecraft:model", "model": f"{ID}:item/mallet"},
                }
            ],
            "fallback": {"type": "minecraft:model", "model": f"{ID}:item/mallet_in_hand"},
        }
    }
    assert tree["lang/en_us.json"] == {f"item.{ID}.mallet": "Mallet"}
    model = tree["models/item/mallet_in_hand.json"]
    assert model["textures"]["texture"] == f"{ID}:item/mallet_in_hand"
    missing = [note for result in results for note in result.notes if "flat texture" in note]
    assert bool(missing) is not icon_first


def test_a_3d_item_alone(service: TextureService, mod: Path) -> None:
    _make(service, HELD)
    _export(service, "mallet_in_hand", mod)
    assert _tree(mod)["items/mallet_in_hand.json"] == _flat("item/mallet_in_hand")


def test_before_item_definitions(service: TextureService, mod: Path) -> None:
    _make(service, _block("ruby_ore"))
    _export(service, "ruby_ore", mod, item_definitions=False)
    tree = _tree(mod)
    assert tree["models/item/ruby_ore.json"] == {"parent": f"{ID}:block/ruby_ore"}
    assert not [name for name in tree if name.startswith("items/")]


# --- CA3, CA4, CA5 ---------------------------------------------------------------------------
def test_what_is_there_stays(service: TextureService, mod: Path) -> None:
    _make(service, grid_gem(name="gem"))
    model = _assets(mod) / "models/item/gem.json"
    model.parent.mkdir(parents=True)
    model.write_text('{"mine": true}')
    result = _export(service, "gem", mod)
    assert result.skipped == (model,)
    assert model.read_text() == '{"mine": true}'
    again = _export(service, "gem", mod)
    assert (again.created, again.updated, len(again.unchanged)) == ((), (), 2)
    assert _export(service, "gem", mod, overwrite=True).updated == (model,)
    assert "parent" in json.loads(model.read_text())


def test_the_names_of_the_user_stay(service: TextureService, mod: Path) -> None:
    lang = _assets(mod) / "lang/en_us.json"
    lang.parent.mkdir(parents=True)
    lang.write_text('{\n\t"b": "Café",\n\t"a": "Tea"\n}\n', encoding="utf-8")
    _make(service, grid_gem(name="gem"))
    assert lang in _export(service, "gem", mod).updated
    key = f"item.{ID}.gem"
    assert lang.read_text(encoding="utf-8") == (
        f'{{\n\t"b": "Café",\n\t"a": "Tea",\n\t"{key}": "Gem"\n}}\n'
    )
    _export(service, "gem", mod, display_name="Blue Gem")
    _export(service, "gem", mod)
    assert json.loads(lang.read_text())[key] == "Blue Gem"


def test_dry_run_only_tells(service: TextureService, mod: Path) -> None:
    _make(service, grid_gem(name="gem"))
    plan = _export(service, "gem", mod, dry_run=True)
    assert not _assets(mod).exists()
    assert _export(service, "gem", mod).created == plan.created


# --- CA6, CA8 --------------------------------------------------------------------------------
def test_a_broken_language_file_stops_everything(service: TextureService, mod: Path) -> None:
    lang = _assets(mod) / "lang/en_us.json"
    lang.parent.mkdir(parents=True)
    lang.write_text("{oops")
    _make(service, grid_gem(name="gem"))
    with pytest.raises(ExportError, match="not a valid language file"):
        _export(service, "gem", mod)
    assert [p.name for p in _assets(mod).rglob("*") if p.is_file()] == ["en_us.json"]


def test_a_failure_half_way_is_undone(
    service: TextureService, mod: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    texture = _assets(mod) / "textures/item/gem.png"
    texture.parent.mkdir(parents=True)
    texture.write_bytes(b"old")
    _make(service, grid_gem(name="gem"))
    write = Path.write_bytes

    def fail(self: Path, data: bytes) -> int:
        if self.parent.name == "lang":
            raise OSError(28, "No space left on device")
        return write(self, data)

    monkeypatch.setattr(files_module.Path, "write_bytes", fail)
    with pytest.raises(ExportError, match=r"No space left.*Nothing was changed"):
        _export(service, "gem", mod, overwrite=True)
    assert texture.read_bytes() == b"old"
    assert [p for p in _assets(mod).rglob("*") if p.is_file()] == [texture]
    assert not (_assets(mod) / "models").exists()


@pytest.mark.parametrize("modid", ["Ogre", "ogre mod", ""])
def test_invalid_mod_id(modid: str) -> None:
    with pytest.raises(ValidationError):
        ExportSpec(modid=modid, root=Path())


# --- finding the folder ----------------------------------------------------------------------
@pytest.mark.parametrize("inside", [".", "src/main/resources", "src/main/resources/assets/ogremod"])
def test_any_folder_of_the_mod_works(service: TextureService, mod: Path, inside: str) -> None:
    _make(service, grid_gem(name="gem"))
    (mod / inside).mkdir(parents=True, exist_ok=True)
    result = _export(service, "gem", mod / inside)
    assert result.root == mod / "src/main/resources"
    assert (_assets(mod) / "textures/item/gem.png").is_file()


def test_a_folder_or_id_that_looks_wrong(service: TextureService, mod: Path) -> None:
    _make(service, grid_gem(name="gem"))
    with pytest.raises(ExportError, match="folder not found"):
        _export(service, "gem", mod / "nope")
    (_assets(mod).parent / "othermod").mkdir(parents=True)
    assert "only othermod: right id?" in _export(service, "gem", mod, dry_run=True).notes[0]


def test_only_generated_textures(service: TextureService, mod: Path) -> None:
    with pytest.raises(SpecError, match="no generated texture named 'gem': none yet"):
        _export(service, "gem", mod)


def test_a_spec_can_export_by_itself(service: TextureService, mod: Path) -> None:
    target = {"modid": ID, "root": str(mod)}
    result = service.generate(TextureSpec.model_validate(grid_gem(name="gem", export=target)))
    assert result.exported is not None
    assert len(result.exported.created) == 4
