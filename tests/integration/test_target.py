"""SPEC-036: textures and files for the Minecraft of the user's mod."""

import json
from pathlib import Path
from typing import Any

import pytest

from helpers.grid import grid_gem
from helpers.vanilla import install
from texture_gen.application import TextureService
from texture_gen.core.model.angles import ANGLES
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameTarget
from texture_gen.errors import ExportError, SpecError, TextureGenError
from texture_gen.infra.vanilla import VanillaLibrary

ID = "magi"
FORGE = GameTarget(version="1.20.1", loader="forge")


def _service(tmp_path: Path, target: GameTarget | None = None) -> TextureService:
    library = VanillaLibrary(tmp_path / "game", tmp_path / "cache")
    return TextureService(tmp_path / "out", vanilla=library, target=target)


@pytest.fixture
def forge(tmp_path: Path) -> TextureService:
    return _service(tmp_path, FORGE)


@pytest.fixture
def mod(tmp_path: Path) -> Path:
    (tmp_path / "mod/src/main/resources").mkdir(parents=True)
    return tmp_path / "mod"


def _held(**part: Any) -> dict[str, Any]:
    thing = {"name": "a", "cubes": [{"origin": [0, 0, 0], "size": [2, 9, 2]}], **part}
    return {
        "name": "mallet_in_hand",
        "kind": "item",
        "mode": "compose",
        "in_hand": {"icon": "mallet"},
        "compose": {
            "model": {"parts": [thing]},
            "materials": {"wood": {"color": "#6b4423"}},
            "layers": [{"material": "wood", "part": "a"}],
        },
    }


def _make(service: TextureService, data: dict[str, Any]) -> Any:
    return service.generate(TextureSpec.model_validate(data))


def _export(service: TextureService, name: str, mod: Path, **options: Any) -> Any:
    return service.export_texture(name, ExportSpec(modid=ID, root=mod, **options))


def _tree(mod: Path) -> dict[str, Any]:
    assets = mod / "src/main/resources/assets" / ID
    return {str(p.relative_to(assets)): json.loads(p.read_text()) for p in assets.rglob("*.json")}


# --- CA1 -------------------------------------------------------------------------------------
def test_nothing_the_game_does_not_read(forge: TextureService, mod: Path) -> None:
    stone = {"materials": {"a": {"color": "#7a7a7a"}}, "layers": [{"material": "a"}]}
    _make(forge, grid_gem(name="gem"))
    _make(forge, {"name": "ore", "kind": "block", "mode": "compose", "compose": stone})
    _make(forge, _held())
    for name in ("gem", "ore", "mallet_in_hand"):
        _export(forge, name, mod)
    tree = _tree(mod)
    assert not [name for name in tree if name.startswith("items/")]
    assert tree["models/item/ore.json"] == {"parent": f"{ID}:block/ore"}
    assert "on_shelf" not in json.dumps(tree)


# --- CA3 -------------------------------------------------------------------------------------
def test_the_file_and_the_warning_agree(forge: TextureService) -> None:
    result = _make(forge, _held(rotation=[0, 0, 30]))
    issue = next(i for i in result.report.issues if i.code == "ANGLE_LIMITED")
    assert "a [0, 0, 30] -> [0, 0, 22.5]" in issue.message
    assert "GeckoLib" not in issue.hint
    data = json.loads(result.item_model_path.read_text())
    assert all(abs(e["rotation"]["angle"]) == 22.5 for e in data["elements"])
    far = _make(forge, _held(rotation=[20, 35, 50])).report.issues
    assert "GeckoLib" in next(i for i in far if i.code == "ANGLE_LIMITED").hint


def test_the_preview_is_the_same_for_the_angle_used(tmp_path: Path) -> None:
    images = []
    for i, angle in enumerate((22.5, 30)):
        result = _make(_service(tmp_path / str(i), FORGE), _held(rotation=[0, 0, angle]))
        images.append(result.preview_paths[0].read_bytes())
    assert images[0] == images[1]


def test_a_mob_turns_freely(forge: TextureService) -> None:
    mob = {k: v for k, v in _held(rotation=[0, 0, 30]).items() if k != "in_hand"}
    result = _make(forge, {**mob, "kind": "entity"})
    assert "ANGLE_LIMITED" not in {i.code for i in result.report.issues}


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("icon_first", [True, False])
def test_an_item_with_an_icon_on_forge(forge: TextureService, mod: Path, icon_first: bool) -> None:
    _make(forge, grid_gem(name="mallet"))
    _make(forge, _held(rotation=[0, 0, 40]))
    names = ["mallet", "mallet_in_hand"]
    results = [_export(forge, name, mod) for name in (names if icon_first else names[::-1])]
    assert not [path for result in results for path in result.skipped]
    tree = _tree(mod)
    drawing = {"parent": "minecraft:item/generated", "textures": {"layer0": f"{ID}:item/mallet"}}
    assert tree["models/item/mallet.json"] == {
        "loader": "forge:separate_transforms",
        "gui_light": "front",
        "base": {"parent": f"{ID}:item/mallet_in_hand"},
        "perspectives": dict.fromkeys(("gui", "ground", "fixed"), drawing),
    }
    solid = tree["models/item/mallet_in_hand.json"]
    assert all(e["rotation"]["angle"] in ANGLES for e in solid["elements"])
    for name in names:
        assert not _export(forge, name, mod).skipped
    assert _tree(mod) == tree


def test_an_item_with_an_icon_on_fabric(tmp_path: Path, mod: Path) -> None:
    service = _service(tmp_path, GameTarget(version="1.20.1", loader="fabric"))
    _make(service, _held())
    assert any("Forge" in note for note in _export(service, "mallet_in_hand", mod).notes)
    assert list(_tree(mod)) == ["models/item/mallet_in_hand.json"]


def test_a_model_made_for_another_version(tmp_path: Path, mod: Path) -> None:
    _make(_service(tmp_path), _held())
    with pytest.raises(ExportError, match="generate it again"):
        _export(_service(tmp_path, FORGE), "mallet_in_hand", mod)


# --- CA5 -------------------------------------------------------------------------------------
def test_the_textures_of_that_version(tmp_path: Path, forge: TextureService) -> None:
    game = tmp_path / "game"
    install(game, "26.4.1", "2026-09-01T00:00:00+00:00")
    ore = {
        "name": "ore",
        "kind": "block",
        "mode": "vanilla",
        "vanilla": {"texture": "block/diamond_ore", "recolor": [{"to": "#d01c3a"}]},
    }
    with pytest.raises(TextureGenError, match=r"1\.20\.1 is not available"):
        _make(forge, ore)
    with pytest.raises(TextureGenError, match=r"1\.20\.1 is not available"):
        _make(forge, grid_gem(name="gem", compare_with="item/diamond_sword"))
    install(game, "1.20.1", "2023-06-12T00:00:00+00:00")
    result = _make(forge, ore)
    assert result.report.spec.vanilla.version == "1.20.1"
    assert forge.vanilla_textures("ore").version == "1.20.1"
    assert forge.vanilla_texture("block/stone").version == "1.20.1"


# --- CA7 -------------------------------------------------------------------------------------
def test_the_environment_and_the_spec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEXGEN_MINECRAFT_VERSION", "1.20.1")
    monkeypatch.setenv("TEXGEN_MOD_LOADER", "forge")
    service = _service(tmp_path)
    assert service.target == FORGE
    assert _make(service, grid_gem(name="gem")).report.spec.target == FORGE
    own = _make(service, grid_gem(name="gem", target={"version": "26.4.1"})).report.spec.target
    assert own == GameTarget(version="26.4.1", loader="forge")
    monkeypatch.setenv("TEXGEN_MOD_LOADER", "rift")
    with pytest.raises(SpecError, match="'rift'"):
        _service(tmp_path)


# --- CA6 -------------------------------------------------------------------------------------
def test_without_a_target_the_spec_stays(tmp_path: Path) -> None:
    assert _make(_service(tmp_path), grid_gem(name="gem")).report.spec.target is None
