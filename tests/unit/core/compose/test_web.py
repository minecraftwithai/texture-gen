"""SPEC-035: a skin stretched between ribs, and drawings that go through a blade."""

from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError
from scipy import ndimage

from texture_gen.core.compose import layer_strokes
from texture_gen.core.compose.web import web_cells
from texture_gen.core.model import resolve_model
from texture_gen.core.model.surface import surface
from texture_gen.domain.compose import ComposeSpec, LayerSpec, Web
from texture_gen.domain.model import ModelSpec, PartFace

RIBS = (((1, 14), (6, 5), (14, 1)), ((1, 14), (17, 9)), ((1, 14), (15, 18)), ((1, 14), (6, 20)))
SIZE = (24, 20)


def _web(**extra: Any) -> Web:
    return Web.model_validate({"ribs": RIBS, "tones": "abc", "rib": "RT", **extra})


def test_ribs_are_whole() -> None:
    cells = web_cells(_web(), *SIZE)
    ribs = np.isin(cells, ["R", "T"])
    assert ndimage.label(ribs, np.ones((3, 3)))[1] == 1
    for rib in RIBS:
        assert cells[rib[0][1], rib[0][0]] == "R"
        assert cells[rib[-1][1], rib[-1][0]] == "T"


@pytest.mark.parametrize("dip", [0, 0.25, 0.6])
def test_the_skin_has_no_holes(dip: float) -> None:
    whole = web_cells(_web(dip=dip), *SIZE) != "."
    assert (ndimage.binary_fill_holes(whole) == whole).all()
    assert ndimage.label(whole)[1] == 1


def test_a_deeper_dip_leaves_less_skin() -> None:
    areas = [(web_cells(_web(dip=dip), *SIZE) != ".").sum() for dip in (0, 0.25, 0.6)]
    assert areas == sorted(areas, reverse=True)
    assert areas[0] > areas[-1]


def test_a_straight_edge_stops_between_the_tips() -> None:
    cells = web_cells(Web(ribs=(((0, 0), (10, 0)), ((0, 8), (10, 8))), tones="a", dip=0), 12, 14)
    assert (cells[:9, :11] == "a").all()
    assert (cells == "a").sum() == 99


def test_tones_go_from_the_root_to_the_edge() -> None:
    cells = web_cells(Web(ribs=(((0, 0), (11, 0)), ((0, 4), (11, 4))), tones="ab.d", dip=0), 5, 12)
    assert "".join(cells[2]) == "aaabbb...ddd"


def test_ragged_is_always_the_same_and_only_takes_the_edge() -> None:
    smooth, ragged = web_cells(_web(), *SIZE), web_cells(_web(edge="ragged"), *SIZE)
    assert (ragged == web_cells(_web(edge="ragged"), *SIZE)).all()
    assert set(smooth[smooth != ragged]) <= {"b", "c"}
    assert (smooth != ragged).any()


@pytest.mark.parametrize("edge", ["smooth", "ragged"])
def test_mirrored_ribs_give_a_mirrored_web(edge: str) -> None:
    ribs = [[(19 - x, y) for x, y in rib] for rib in RIBS]
    flipped = web_cells(_web(ribs=ribs, edge=edge), *SIZE)
    assert (flipped[:, ::-1] == web_cells(_web(edge=edge), *SIZE)).mean() > 0.985


@pytest.mark.parametrize(
    ("face", "size"),
    [("left", [0, 20, 24]), ("front", [20, 24, 0]), ("top", [20, 0, 24]), ("back", [20, 24, 0])],
)
def test_through_matches_on_both_sides(face: str, size: list[int]) -> None:
    fin = {"name": "fin", "cubes": [{"origin": [0, 0, 0], "size": size}]}
    model = resolve_model(ModelSpec.model_validate({"parts": [fin]}))
    layer = LayerSpec.model_validate(
        {"part": "fin", "face": face, "through": True, "shape": _web().model_dump()}
    )
    legend = {char: f"#0000{index}0" for index, char in enumerate("abcRT")}
    spec = ComposeSpec.model_validate({"model": model, "legend": legend, "layers": [layer]})
    paint = np.full(model.atlas, "", dtype="<U7")
    for stroke in layer_strokes(spec, layer, model.atlas, model=model):
        for piece in stroke.pieces:
            paint[piece] = stroke.paint
    skin = surface(model.parts[0].cubes, PartFace.ALL, *model.atlas)
    assert skin is not None
    seen: dict[tuple[float, ...], set[str]] = {}
    for row, col, point in zip(skin.rows, skin.cols, skin.points, strict=True):
        seen.setdefault(tuple(point), set()).add(str(paint[row, col]))
    assert len(seen) * 2 == len(skin)
    assert all(len(paints) == 1 for paints in seen.values())
    assert len(set.union(*seen.values())) > 3


def test_errors_say_what_to_change() -> None:
    with pytest.raises(ValidationError, match="ribs"):
        _web(ribs=[[[0, 0], [1, 1]]])
    with pytest.raises(ValidationError, match=r"ribs\[1\] is a single pixel"):
        _web(ribs=[[[0, 0], [1, 1]], [[2, 2], [2, 2]]])
    for extra in ({}, {"part": "fin"}, {"part": "fin", "face": "sides"}):
        with pytest.raises(ValidationError, match=r"'through'.*'face'"):
            LayerSpec.model_validate({"material": "a", "through": True, **extra})
