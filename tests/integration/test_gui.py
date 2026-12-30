"""SPEC-041: the pieces of a screen, from the drawing to the files of the mod."""

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from PIL import Image
from pydantic import ValidationError

from conftest import GoldenCheck
from texture_gen.application import TextureService
from texture_gen.core.gui import stretched
from texture_gen.domain.gui import GuiPiece, GuiSpec, Stretch, place
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameTarget
from texture_gen.infra.vanilla import VanillaLibrary

GAME = Path(os.environ.get("TEXGEN_TEST_1_20_1", "/nonexistent"))
LEGEND = {"k": "#1e1b22", "l": "#8d8796", "m": "#5a5563", "d": "#3a3642", "g": "#e8c25a"}


def _grid(*rows: str, x: int = 0, y: int = 0) -> dict[str, Any]:
    return {"shape": {"type": "grid", "rows": list(rows), "x": x, "y": y}}


def _box(width: int, height: int, tones: str = "kldm") -> dict[str, Any]:
    k, light, d, m = tones
    middle = [k + light + m * (width - 4) + d + k] * (height - 4)
    top, bottom = k + light * (width - 3) + d + k, k + light + d * (width - 3) + k
    return _grid(k * width, top, *middle, bottom, k * width)


FRAME = _grid("gggggggg", *["g......g"] * 6, "gggggggg")
PANEL = {
    "name": "panel",
    "size": [12, 10],
    "layers": [_box(12, 10)],
    "stretch": {"type": "nine_slice", "border": [2, 3, 2, 3]},
    "show_at": [[30, 20]],
}
BUTTON = {
    "name": "button",
    "size": [8, 8],
    "layers": [_box(8, 8)],
    "states": {"hover": [FRAME], "off": [_box(8, 8, "kddd")]},
    "replace": ["off"],
}
BAR = {
    "name": "bar",
    "size": [10, 4],
    "layers": [_box(10, 4)],
    "states": {"full": [_grid("gggggg", x=2, y=1)]},
    "fill": "right",
}


def _gui(*pieces: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {
        "name": "magi_gui",
        "kind": "gui",
        "mode": "compose",
        "compose": {"legend": LEGEND},
        "gui": {"pieces": list(pieces), **more},
    }


SCREEN = _gui(PANEL, BUTTON, BAR)


def _service(folder: Path, version: str) -> TextureService:
    return TextureService(folder, target=GameTarget(version=version, loader="forge"))


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return _service(tmp_path / "out", "1.20.1")


def _make(service: TextureService, data: dict[str, Any]) -> TextureResult:
    return service.generate(TextureSpec.model_validate(data))


def _export(service: TextureService, mod: Path) -> tuple[dict[str, Path], list[str]]:
    (mod / "src/main/resources").mkdir(parents=True)
    notes = service.export_texture("magi_gui", ExportSpec(modid="magi", root=mod)).notes
    assets = mod / "src/main/resources/assets/magi"
    return {str(p.relative_to(assets)): p for p in assets.rglob("*") if p.is_file()}, list(notes)


def _pixels(path: Path) -> Any:
    return np.asarray(Image.open(path).convert("RGBA"))


def _codes(result: TextureResult) -> set[str]:
    return {issue.code for issue in result.report.issues}


def _look(sheet: Any, data: dict[str, Any], piece: str, look: str = "normal") -> Any:
    own = data["pieces"][piece]
    (x, y), (width, height) = own["at"][look], own["size"]
    return sheet[y : y + height, x : x + width]


# --- CA1 -------------------------------------------------------------------------------------
def test_the_places_cut_each_piece(service: TextureService) -> None:
    made = _make(service, SCREEN)
    assert made.gui_path is not None
    data = json.loads(made.gui_path.read_text())
    sheet = _pixels(made.texture_paths[0])
    assert data["format"] == 1
    assert list(sheet.shape[:2]) == data["sheet"][::-1]
    gold = np.array([0xE8, 0xC2, 0x5A])

    normal, hover = _look(sheet, data, "button"), _look(sheet, data, "button", "hover")
    assert (hover[0, :, :3] == gold).all()
    assert (hover[1:-1, 1:-1] == normal[1:-1, 1:-1]).all()
    assert (_look(sheet, data, "bar", "full")[1, 2:8, :3] == gold).all()
    painted = sum(
        own["size"][0] * own["size"][1] * len(own["at"]) for own in data["pieces"].values()
    )
    assert (sheet[..., 3] > 0).sum() == painted
    assert data["pieces"]["panel"]["stretch"] == {"type": "nine_slice", "border": [2, 3, 2, 3]}
    assert data["pieces"]["bar"]["fill"] == "right"


def test_a_patch_uses_the_places_of_the_sheet(service: TextureService) -> None:
    made = _make(service, SCREEN)
    assert made.gui_path is not None
    x, y = json.loads(made.gui_path.read_text())["pieces"]["bar"]["at"]["full"]
    patched = service.patch(made.texture_paths[0], [PixelEdit(x=x, y=y, color="#ff00ff")])
    before, after = SCREEN, _pixels(patched.texture_paths[0])
    assert after[y, x].tolist() == [255, 0, 255, 255]
    _make(service, before)
    assert (np.argwhere((_pixels(made.texture_paths[0]) != after).any(axis=-1)) == [[y, x]]).all()


def test_golden_pieces(service: TextureService, golden: GoldenCheck) -> None:
    golden("preview/gui_pieces", _pixels(_make(service, SCREEN).preview_paths[0]))


# --- CA3 -------------------------------------------------------------------------------------
_SIDES = st.tuples(st.integers(1, 60), st.integers(1, 40))


@given(sizes=st.lists(_SIDES, min_size=1, max_size=12), last=_SIDES)
def test_a_piece_at_the_end_moves_nothing(
    sizes: list[tuple[int, int]], last: tuple[int, int]
) -> None:
    layer = _grid("k")
    pieces = [
        GuiPiece.model_validate({"name": f"p{i}", "size": size, "layers": [layer]})
        for i, size in enumerate([*sizes, last])
    ]
    before, after = (place(GuiSpec(pieces=tuple(own))) for own in (pieces[:-1], pieces))
    if before.size == after.size:
        assert before.places.items() <= after.places.items()
    used = np.zeros(after.size[::-1], dtype=int)
    for piece in pieces:
        x, y = after.places[piece.name]["normal"]
        assert x + piece.size[0] <= after.size[0]
        assert y + piece.size[1] <= after.size[1]
        used[y : y + piece.size[1] + 1, x : x + piece.size[0] + 1] += 1
    assert used.max() == 1  # with one empty pixel around


# --- CA5 -------------------------------------------------------------------------------------
def test_old_and_new_versions_show_the_same(service: TextureService, tmp_path: Path) -> None:
    made = _make(service, SCREEN)
    old, notes = _export(service, tmp_path / "old")
    assert set(old) == {"textures/gui/magi_gui.png", "gui_sheets/magi_gui.json"}
    assert any("ignores gui_sheets/magi_gui.json" in note for note in notes)
    data = json.loads(old["gui_sheets/magi_gui.json"].read_text())
    assert made.gui_path is not None
    assert data == json.loads(made.gui_path.read_text())

    newer = _service(tmp_path / "new_out", "1.21.4")
    _make(newer, SCREEN)
    new, notes = _export(newer, tmp_path / "new")
    folder = "textures/gui/sprites/magi_gui"
    names = ("panel", "button", "button_hover", "button_off", "bar", "bar_full")
    assert set(new) == {*(f"{folder}/{n}.png" for n in names), f"{folder}/panel.png.mcmeta"}
    assert any("'magi:magi_gui/<piece>'" in note for note in notes)
    sheet = _pixels(old["textures/gui/magi_gui.png"])
    for piece, own in data["pieces"].items():
        for look in own["at"]:
            name = piece if look == "normal" else f"{piece}_{look}"
            assert (_pixels(new[f"{folder}/{name}.png"]) == _look(sheet, data, piece, look)).all()
    assert json.loads(new[f"{folder}/panel.png.mcmeta"].read_text()) == {
        "gui": {
            "scaling": {
                "type": "nine_slice",
                "width": 12,
                "height": 10,
                "border": {"left": 2, "top": 3, "right": 2, "bottom": 3},
            }
        }
    }


# --- CA6 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("data", "message"),
    [
        (
            _gui({**PANEL, "stretch": {"type": "nine_slice", "border": 6}}),
            "leave no middle in 12x10",
        ),
        (_gui({**PANEL, "show_at": [[3, 20]]}), "at least [4, 6]"),
        (_gui({**PANEL, "stretch": {"type": "tile", "border": 2}}), "only for 'nine_slice'"),
        (_gui({**BUTTON, "show_at": [[30, 20]]}), "'show_at' needs 'stretch'"),
        (_gui({**BUTTON, "replace": ["of"]}), "not one of its states (hover, off)"),
        (
            _gui({**BUTTON, "states": {"normal": [FRAME]}, "replace": []}),
            "is 'layers', not a state",
        ),
        (_gui({**BAR, "states": {}}), "needs the state 'full'"),
        (_gui(PANEL, PANEL), "two drawings are called 'panel'"),
        (_gui(BUTTON, {**PANEL, "name": "button_hover"}), "two drawings are called 'button_hover'"),
        (_gui(PANEL, BUTTON, sheet=[16, 16]), "do not fit in a sheet of 16x16: use 32x32"),
        ({**_gui(PANEL), "kind": "item"}, "only for kind='gui'"),
        ({**_gui(PANEL), "gui": None}, "kind='gui' needs 'gui'"),
        (
            {**_gui(PANEL), "compose": {"legend": LEGEND, "layers": [FRAME]}},
            "leave compose.layers empty",
        ),
    ],
)
def test_errors_say_what_to_change(data: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError) as caught:
        TextureSpec.model_validate(data)
    assert message in str(caught.value)


# --- Warnings --------------------------------------------------------------------------------
def test_a_good_set_has_no_warning(service: TextureService) -> None:
    assert not _codes(_make(service, SCREEN))


def test_warnings(service: TextureService) -> None:
    slope = {**PANEL, "layers": [_box(12, 10), _grid("kddmmlll", x=2, y=4)]}
    assert _codes(_make(service, _gui(slope))) == {"GUI_SEAM"}
    same = {**BUTTON, "states": {"hover": [_box(8, 8)]}, "replace": []}
    assert _codes(_make(service, _gui(same))) == {"GUI_STATE"}
    huge = {**BUTTON, "name": "big", "size": [300, 8]}
    assert _codes(_make(service, _gui(huge))) == {"GUI_SHEET"}


def test_many_pieces_still_fit_in_the_preview(service: TextureService) -> None:
    pieces = [{**BUTTON, "name": f"b{i}", "size": [40, 40]} for i in range(40)]
    assert max(_pixels(_make(service, _gui(*pieces)).preview_paths[0]).shape) <= 1568


# --- The game's own --------------------------------------------------------------------------
@pytest.mark.skipif(not GAME.is_file(), reason="needs the 1.20.1 jar")
def test_a_piece_of_the_game_is_a_start(tmp_path: Path) -> None:
    library = VanillaLibrary(GAME.parents[2], tmp_path / "cache")
    service = TextureService(
        tmp_path / "out", vanilla=library, target=GameTarget(version="1.20.1", loader="forge")
    )
    button = {"type": "sprite", "name": "gui/widgets", "box": [0, 66, 200, 20], "x": 0, "y": 0}
    piece = {
        "name": "button",
        "size": [200, 20],
        "layers": [{"shape": button}],
        "stretch": {"type": "nine_slice", "border": [20, 4, 20, 4]},
        "show_at": [[98, 20]],
    }
    made = _make(service, {**_gui(piece), "compare_with": "gui/widgets"})
    game = library.read_texture("gui/widgets", "1.20.1")
    ours = _pixels(made.texture_paths[0])[:20, :200]
    assert (ours == game[66:86, :200]).all()
    small = stretched(ours, Stretch(type="nine_slice", border=(20, 4, 20, 4)), (98, 20))
    assert (small[:, -20:] == game[66:86, 180:200]).all()

    recolor = {"texture": "gui/widgets", "recolor": [{"to": "#8a5a30"}]}
    whole = {"name": "widgets", "kind": "gui", "mode": "vanilla", "vanilla": recolor}
    assert _pixels(_make(service, whole).texture_paths[0]).shape == (256, 256, 4)
    assert service.vanilla_texture("gui/widgets").size == 256
