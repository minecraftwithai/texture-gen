"""SPEC-042: screens put together from pieces, texts and icons."""

import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from conftest import GoldenCheck
from helpers.screen import PIECES, FontLibrary
from texture_gen.application import TextureService
from texture_gen.domain.screen import Override, ScreenResult, ScreenSpec
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameTarget
from texture_gen.errors import SpecError, VanillaError
from texture_gen.infra.vanilla import VanillaLibrary

GAME = Path(os.environ.get("TEXGEN_TEST_1_20_1", "/nonexistent"))


def _item(name: str, size: int) -> dict[str, Any]:
    layer = {"shape": {"type": "ellipse", "cx": size / 2, "cy": size / 2, "rx": 5, "ry": 5}}
    drawn = {"shape": {"type": "grid", "rows": ["gg", "gg"], "x": 7, "y": 7}}
    legend, metal = {"g": "#ffe9a0"}, {"gold": {"color": "#c08a2a"}}
    return {
        "name": name,
        "kind": "item",
        "size": size,
        "mode": "compose",
        "compose": {
            "legend": legend,
            "materials": metal,
            "layers": [{**layer, "material": "gold"}, drawn],
        },
    }


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    service = TextureService(
        tmp_path / "out",
        vanilla=FontLibrary(tmp_path / "none"),
        target=GameTarget(version="1.20.1", loader="forge"),
    )
    for data in (PIECES, _item("coin", 16), _item("large_coin", 32)):
        service.generate(TextureSpec.model_validate(data))
    return service


def _node(name: str, x: int, y: int, state: str = "normal") -> dict[str, Any]:
    icon = {"id": f"{name}_icon", "type": "icon", "texture": "coin", "anchor": "center"}
    piece = {"id": name, "type": "piece", "piece": "kit/node", "state": state}
    return {**piece, "anchor": "top", "at": [x, y], "children": [icon]}


def _text(name: str, text: str, **more: Any) -> dict[str, Any]:
    return {"id": name, "type": "text", "text": text, **more}


def _screen(*elements: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"name": "tree", "background": "dark", "elements": list(elements), **more}


def _panel(*children: dict[str, Any], size: tuple[int, int] = (200, 160)) -> dict[str, Any]:
    piece = {"id": "panel", "type": "piece", "piece": "kit/panel", "size": size}
    return {**piece, "anchor": "center", "children": list(children)}


TREE = _screen(
    _panel(
        _text("title", "bola á", anchor="top", at=[0, 8]),
        _node("root", 0, 30, "bought"),
        _node("left", -50, 90),
        _node("right", 50, 90),
        {"id": "l1", "type": "line", "link": ["root", "left"], "color": "#e8c25a"},
        {"id": "l2", "type": "line", "link": ["root", "right"]},
        {
            "id": "mana_bar",
            "type": "bar",
            "piece": "kit/bar",
            "value": 0.5,
            "anchor": "bottom_left",
            "at": [8, -8],
        },
        {"id": "bag", "type": "slots", "grid": [3, 1], "anchor": "bottom_right", "at": [-8, -8]},
    )
)


def _preview(service: TextureService, data: Any, overrides: Any = None) -> ScreenResult:
    changes = {name: Override.model_validate(own) for name, own in (overrides or {}).items()}
    return service.preview_screen(ScreenSpec.model_validate(data), changes)


def _pixels(result: ScreenResult) -> Any:
    return np.asarray(Image.open(result.preview_path).convert("RGB"))


def _window(result: ScreenResult) -> Any:
    """The screen itself, one pixel per pixel: the enlarged view reduced."""
    return _pixels(result)[26 : 26 + 240 * 3 : 3, 12 : 12 + 427 * 3 : 3]


def _codes(result: ScreenResult) -> list[str]:
    return [issue.code for issue in result.issues]


def _data(result: ScreenResult) -> dict[str, Any]:
    data = json.loads(result.screen_path.read_text())
    return {element["id"]: element for element in data["elements"]}


# --- Goldens ---------------------------------------------------------------------------------
def test_golden_tree(service: TextureService, golden: GoldenCheck) -> None:
    result = _preview(service, TREE)
    assert result.issues == ()
    golden("preview/screen_tree", np.asarray(Image.open(result.preview_path).convert("RGBA")))


def test_golden_canvas(service: TextureService, golden: GoldenCheck) -> None:
    nodes = [_node(f"n{i}", (i % 5 - 2) * 120, 20 + i // 5 * 100) for i in range(20)]
    lines = [{"id": f"l{i}", "type": "line", "link": [f"n{i}", f"n{i + 5}"]} for i in range(15)]
    title = {**_text("title", "bola", anchor="top", at=[0, 6]), "fixed": True}
    data = _screen(*nodes, *lines, title, canvas=[700, 400], scroll=[140, 60], background="dim")
    result = _preview(service, data)
    assert result.issues == ()
    golden("preview/screen_canvas", np.asarray(Image.open(result.preview_path).convert("RGBA")))


# --- CA5 -------------------------------------------------------------------------------------
def test_the_places_are_the_ones_of_the_image(service: TextureService) -> None:
    result = _preview(service, TREE)
    data, img = _data(result), _window(result)
    root, bar, title = data["root"], data["mana_bar"], data["title"]
    gold = [0xE8, 0xC2, 0x5A]
    corner = img[root["y"], root["x"]].tolist()
    assert corner == gold
    assert img[root["y"] + root["height"] - 1, root["x"] + root["width"] - 1].tolist() == gold
    row = img[bar["y"] + 2, bar["x"] : bar["x"] + bar["width"]]
    assert (row == gold).all(axis=1).sum() == 19  # half of 40, but the border
    letters = img[title["y"] : title["y"] + 7, title["x"] : title["x"] + title["width"]]
    assert (letters == 255).all(axis=-1).any(axis=0)[0]
    assert title["width"] == 6 + 6 + 3 + 6 + 4 + 6
    x, y = data["l1"]["points"][2]  # the corner over 'left'; the other one is shared with l2
    assert img[y, x].tolist() == gold


def test_the_file_goes_to_the_mod(service: TextureService, tmp_path: Path) -> None:
    result = _preview(service, TREE)
    resources = tmp_path / "mod/src/main/resources"
    resources.mkdir(parents=True)
    done = service.export_texture("tree", ExportSpec(modid="magi", root=tmp_path / "mod"))
    file = resources / "assets/magi/gui_screens/tree.json"
    assert done.created == (file,)
    assert any("ignores gui_screens/tree.json" in note for note in done.notes)
    written = json.loads(file.read_text())
    assert written == json.loads(result.screen_path.read_text())
    assert written["format"] == 1
    assert written["window"] == [427, 240]
    ids = [element["id"] for element in written["elements"]]
    assert ids.index("l1") < ids.index("root")
    root = next(e for e in written["elements"] if e["id"] == "root")
    assert root == {
        "id": "root",
        "type": "piece",
        "parent": "panel",
        "anchor": "top",
        "at": [0, 30],
        "x": 202,
        "y": 70,
        "width": 22,
        "height": 22,
        "piece": "kit/node",
        "state": "bought",
    }
    again = service.export_texture("tree", ExportSpec(modid="magi", root=tmp_path / "mod"))
    assert again.unchanged == (file,)


# --- CA3 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("elements", "code"),
    [
        ([_panel(_text("t", "ab ab ab ab"), size=(40, 20))], "SCREEN_TEXT"),
        ([_panel(_text("t", "ab", color="#303038"))], "SCREEN_CONTRAST"),
        ([_node("a", 0, 0), _node("b", 10, 10)], "SCREEN_OVERLAP"),
        (
            [
                _node("a", 0, 0),
                _node("b", 0, 50),
                _node("c", 0, 100),
                {"id": "l", "type": "line", "link": ["a", "c"]},
            ],
            "SCREEN_LINE",
        ),
        ([{**_node("a", 0, 0), "anchor": "right", "at": [10, 0]}], "SCREEN_OUTSIDE"),
        ([{**_node("a", 0, 0), "anchor": "top_left", "at": [350, 0]}], "SCREEN_SMALL"),
        ([{"id": "a", "type": "icon", "texture": "large_coin"}], "SCREEN_ICON"),
        ([_text("t", "a?")], "SCREEN_LETTER"),
    ],
)
def test_each_warning_in_its_case(
    service: TextureService, elements: list[dict[str, Any]], code: str
) -> None:
    assert set(_codes(_preview(service, _screen(*elements)))) == {code}


def test_wrapped_text_fits(service: TextureService) -> None:
    text = _text("t", "ab ab ab ab", wrap=30, at=[2, 2])
    assert _codes(_preview(service, _screen(_panel(text, size=(40, 24))))) == []


# --- CA6 -------------------------------------------------------------------------------------
@pytest.mark.perf
def test_forty_nodes_in_three_seconds(service: TextureService) -> None:
    nodes = [_node(f"n{i}", (i % 8 - 4) * 100 + 50, 20 + i // 8 * 100) for i in range(40)]
    lines = [{"id": f"l{i}", "type": "line", "link": [f"n{i}", f"n{i + 8}"]} for i in range(32)]
    start = time.perf_counter()
    _preview(service, _screen(*nodes, *lines, canvas=[900, 600]))
    assert time.perf_counter() - start < 3


# --- CA7 -------------------------------------------------------------------------------------
def test_another_moment_of_the_same_screen(service: TextureService) -> None:
    plain = _preview(service, TREE)
    before, places = _window(plain), plain.screen_path.read_text()
    changes = {"left": {"state": "bought"}, "mana_bar": {"value": 1}, "title": {"text": "a"}}
    after = service.preview_screen(
        "tree", {name: Override.model_validate(own) for name, own in changes.items()}
    )
    left = _data(after)["left"]
    assert _window(after)[left["y"], left["x"]].tolist() == [0xE8, 0xC2, 0x5A]
    assert (before[left["y"], left["x"]] != _window(after)[left["y"], left["x"]]).any()
    assert after.screen_path.read_text() == places
    assert (_window(_preview(service, TREE)) == before).all()


def test_unknown_names_list_the_similar_ones(service: TextureService) -> None:
    with pytest.raises(SpecError, match=r"no element 'mana_ba' in 'tree': similar: mana_bar"):
        _preview(service, TREE, {"mana_ba": {"value": 1}})
    with pytest.raises(SpecError, match=r"no screen named 'three' \(none yet\)"):
        service.preview_screen("three")


@pytest.mark.parametrize(
    ("element", "message"),
    [
        ({"type": "piece", "piece": "kit/nod"}, "no piece 'nod': panel, node, bar"),
        ({"type": "piece", "piece": "kits/node"}, "no generated texture named 'kits': similar"),
        ({"type": "piece", "piece": "coin/node"}, "'coin' has no pieces"),
        ({"type": "piece", "piece": "kit/node", "state": "open"}, "no state 'open': normal"),
        ({"type": "piece", "piece": "kit/node", "size": [30, 30]}, "does not stretch"),
        ({"type": "piece", "piece": "kit/panel", "size": [3, 30]}, "at least [4, 4]"),
        ({"type": "bar", "piece": "kit/node"}, "is not a bar"),
        ({"type": "icon", "texture": "coins"}, "no generated texture named 'coins'"),
    ],
)
def test_errors_name_the_element(
    service: TextureService, element: dict[str, Any], message: str
) -> None:
    with pytest.raises(SpecError) as caught:
        _preview(service, _screen({"id": "thing", **element}))
    assert message in str(caught.value)
    assert "element 'thing'" in str(caught.value)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (_screen(_node("a", 0, 0), _node("a", 0, 50)), "two elements are called"),
        (_screen({"id": "a", "type": "text"}), "type='text' needs 'text'"),
        (_screen({"id": "a", "type": "line", "link": ["b", "c"]}), "'b', which is not an element"),
        (_screen(_node("a", 0, 0), window=[200, 200]), "smaller than 320x240"),
        (_screen(_node("a", 0, 0), scroll=[5, 5]), "'scroll' needs 'canvas'"),
        (_screen(_panel({**_node("a", 0, 0), "fixed": True})), "moves with its parent"),
    ],
)
def test_errors_of_the_spec(data: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError) as caught:
        ScreenSpec.model_validate(data)
    assert message in str(caught.value)


def test_a_screen_does_not_take_the_name_of_a_texture(service: TextureService) -> None:
    with pytest.raises(SpecError, match="already a texture"):
        _preview(service, {**TREE, "name": "kit"})


def test_without_the_game_texts_say_how_to_get_it(tmp_path: Path) -> None:
    library = VanillaLibrary(tmp_path / "none", tmp_path / "none")
    service = TextureService(tmp_path / "out", vanilla=library)
    with pytest.raises(VanillaError, match="download_minecraft"):
        _preview(service, _screen(_text("t", "a")))


@pytest.mark.skipif(not GAME.is_file(), reason="needs the 1.20.1 jar")
def test_with_the_game(tmp_path: Path) -> None:
    service = TextureService(
        tmp_path / "out",
        vanilla=VanillaLibrary(GAME.parents[2], tmp_path / "cache"),
        target=GameTarget(version="1.20.1", loader="forge"),
    )
    apple = {"id": "apple", "type": "icon", "texture": "item/apple", "at": [20, 20]}
    result = _preview(service, _screen(apple, _text("t", "Maçã, pão e água", at=[40, 24])))
    assert result.issues == ()
