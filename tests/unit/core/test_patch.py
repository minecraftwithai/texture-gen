import numpy as np
import pytest
from pydantic import ValidationError

from fixtures.images import RED, solid
from texture_gen.core.patch import apply_patch
from texture_gen.domain.color import Color
from texture_gen.domain.patch import PixelEdit
from texture_gen.errors import SpecError


def test_applies_colors_and_transparency() -> None:
    img = solid(4, 4, RED)
    edits = [
        PixelEdit(x=1, y=2, color=Color("#102030")),
        PixelEdit(x=0, y=0, color="transparent"),
    ]
    out = apply_patch(img, edits)
    assert tuple(out[2, 1]) == (0x10, 0x20, 0x30, 255)
    assert tuple(out[0, 0]) == (0, 0, 0, 0)
    assert tuple(img[0, 0]) == (*RED, 255)  # input untouched


def test_later_edits_win() -> None:
    out = apply_patch(
        solid(2, 2, RED),
        [PixelEdit(x=0, y=0, color=Color("#111111")), PixelEdit(x=0, y=0, color=Color("#222222"))],
    )
    assert tuple(out[0, 0]) == (0x22, 0x22, 0x22, 255)


def test_parses_json_like_input() -> None:
    edit = PixelEdit.model_validate({"x": 3, "y": 1, "color": "#3fd4c8"})
    assert edit.color == Color("#3fd4c8")
    assert PixelEdit.model_validate({"x": 0, "y": 0, "color": "transparent"}).color == "transparent"


# --- CA5 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(("x", "y"), [(4, 0), (0, 4), (10, 10)])
def test_out_of_canvas_raises_and_changes_nothing(x: int, y: int) -> None:
    img = solid(4, 4, RED)
    edits = [PixelEdit(x=0, y=0, color="transparent"), PixelEdit(x=x, y=y, color="transparent")]
    with pytest.raises(SpecError, match=r"edit 1.*0 to 3"):
        apply_patch(img, edits)
    assert tuple(img[0, 0]) == (*RED, 255)


@pytest.mark.parametrize(
    "data",
    [
        {"x": -1, "y": 0, "color": "#102030"},
        {"x": 0, "y": 0, "color": "#10203000"},
        {"x": 0, "y": 0, "color": "clear"},
        {"x": 0, "y": 0, "color": "#102030", "alpha": 1},
    ],
)
def test_invalid_edits_are_rejected(data: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PixelEdit.model_validate(data)


def test_edits_may_be_see_through() -> None:
    img = np.zeros((1, 1, 4), dtype=np.uint8)
    out = apply_patch(img, [PixelEdit(x=0, y=0, color=Color("#10203080"))])
    assert tuple(out[0, 0]) == (0x10, 0x20, 0x30, 0x80)


def test_patch_keeps_binary_alpha_and_shape() -> None:
    img = np.zeros((3, 3, 4), dtype=np.uint8)
    out = apply_patch(img, [PixelEdit(x=2, y=2, color=Color("#abcdef"))])
    assert out.shape == (3, 3, 4)
    assert set(np.unique(out[..., 3]).tolist()) == {0, 255}
