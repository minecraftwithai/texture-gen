"""SPEC-042: every element is where the sums done by hand say."""

from typing import Any

import pytest

from texture_gen.core.screen import Rect, lay_out, route
from texture_gen.domain.screen import Element, ScreenSpec
from texture_gen.errors import SpecError


def _measure(element: Element) -> tuple[int, int] | None:
    return element.size


def _screen(*elements: dict[str, Any], **more: Any) -> ScreenSpec:
    return ScreenSpec.model_validate({"name": "test", "elements": list(elements), **more})


def _group(name: str, **more: Any) -> dict[str, Any]:
    return {"id": name, "type": "group", **more}


# --- CA1 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("window", [(320, 240), (427, 241)])
def test_the_nine_anchors(window: tuple[int, int]) -> None:
    width, height = window
    left, middle, right = 0, (width - 20) // 2, width - 20
    top, center, bottom = 0, (height - 10) // 2, height - 10
    expected = {
        "top_left": (left, top),
        "top": (middle, top),
        "top_right": (right, top),
        "left": (left, center),
        "center": (middle, center),
        "right": (right, center),
        "bottom_left": (left, bottom),
        "bottom": (middle, bottom),
        "bottom_right": (right, bottom),
    }
    boxes = [_group(name, anchor=name, size=[20, 10], at=[3, -2]) for name in expected]
    for placed in lay_out(_screen(*boxes, window=window), _measure):
        x, y = expected[placed.element.id]
        assert placed.rect == Rect(x + 3, y - 2, 20, 10)


def test_children_move_with_their_parent() -> None:
    inner = _group("inner", size=[10, 10], anchor="bottom_right", at=[-2, -2])
    middle = _group("middle", size=[40, 40], anchor="center", children=[inner])
    outer = _group("outer", size=[100, 60], at=[7, 9], children=[middle])
    places = {p.element.id: p for p in lay_out(_screen(outer), _measure)}
    assert places["middle"].rect == Rect(7 + 30, 9 + 10, 40, 40)
    assert places["inner"].rect == Rect(37 + 40 - 10 - 2, 19 + 40 - 10 - 2, 10, 10)
    assert places["inner"].parents == ("outer", "middle")


def test_a_group_is_as_large_as_its_children() -> None:
    children = [_group("a", size=[10, 10]), _group("b", size=[5, 30], at=[20, 4])]
    group = _group("group", anchor="center", children=children)
    first = lay_out(_screen(group), _measure)[0]
    assert (first.rect.width, first.rect.height) == (25, 34)
    lost = _group("group", children=[_group("a", size=[10, 10], anchor="center")])
    with pytest.raises(SpecError, match="group 'group' needs a 'size'"):
        lay_out(_screen(lost), _measure)


def test_the_canvas_scrolls_and_what_is_fixed_does_not() -> None:
    boxes = [
        _group("node", size=[10, 10], anchor="bottom_right"),
        _group("title", size=[10, 10], anchor="bottom_right", fixed=True),
    ]
    node, title = lay_out(_screen(*boxes, canvas=[900, 600]), _measure)
    assert (node.rect.x, node.rect.y) == (890, 590)
    assert (title.rect.x, title.rect.y) == (417, 230)


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("last", "elbow"),
    [
        (Rect(100, 180, 20, 20), ((110, 120), (110, 180))),  # below
        (Rect(180, 100, 20, 20), ((120, 110), (180, 110))),  # right
        (Rect(20, 100, 20, 20), ((100, 110), (40, 110))),  # left
        (Rect(140, 200, 20, 20), ((110, 120), (110, 160), (150, 160), (150, 200))),
        (Rect(140, 0, 20, 20), ((110, 100), (110, 60), (150, 60), (150, 20))),
        (Rect(200, 140, 20, 20), ((120, 110), (160, 110), (160, 150), (200, 150))),
    ],
)
def test_lines_join_the_closest_sides(last: Rect, elbow: Any) -> None:
    first = Rect(100, 100, 20, 20)
    assert route(first, last, "elbow") == elbow
    assert route(first, last, "straight") == (elbow[0], elbow[-1])


def test_a_line_goes_behind_what_it_joins() -> None:
    line = {"id": "line", "type": "line", "link": ["a", "b"], "thickness": 3}
    boxes = [_group(name, size=[20, 20], at=at) for name, at in (("a", [0, 0]), ("b", [0, 80]))]
    placed = lay_out(_screen(_group("back", size=[9, 9]), *boxes, line), _measure)
    assert [one.element.id for one in placed] == ["back", "line", "a", "b"]
    assert placed[1].rect == Rect(9, 19, 3, 63)


def test_a_line_does_not_join_what_scrolls_to_what_does_not() -> None:
    line = {"id": "line", "type": "line", "link": ["a", "b"]}
    boxes = [_group("a", size=[9, 9]), _group("b", size=[9, 9], fixed=True)]
    with pytest.raises(SpecError, match="one that is 'fixed'"):
        lay_out(_screen(*boxes, line, canvas=[600, 600]), _measure)
