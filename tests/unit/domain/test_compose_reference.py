"""SPEC-019 CA3: reference colors (ref:N) and region shapes in the compose spec."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpers.reference import guided_item
from texture_gen.domain.compose import ComposeSpec, MaterialSpec, Region
from texture_gen.domain.spec import TextureSpec


def _compose(**data: Any) -> ComposeSpec:
    return ComposeSpec.model_validate(data)


def test_guided_spec_parses(tmp_path: Path) -> None:
    spec = TextureSpec.model_validate(guided_item(tmp_path / "ref.png"))
    assert spec.compose is not None
    assert spec.compose.reference is not None
    assert spec.compose.reference.colors == 3
    assert spec.compose.materials["ruby"].color == "ref:0"
    assert isinstance(spec.compose.layers[0].shape, Region)


@pytest.mark.parametrize("color", ["ref:", "ref:-1", "ref:a", "red"])
def test_bad_colors_are_rejected(color: str) -> None:
    with pytest.raises(ValidationError):
        MaterialSpec.model_validate({"color": color})


def test_ref_colors_need_a_reference() -> None:
    with pytest.raises(ValidationError, match=r"'ref:0'.*reference"):
        _compose(materials={"a": {"color": "ref:0"}}, layers=[{"material": "a"}])


def test_region_needs_a_reference() -> None:
    with pytest.raises(ValidationError, match=r"layers\[0\].*region.*reference"):
        _compose(
            materials={"a": {"color": "#808080"}},
            layers=[{"shape": {"type": "region", "colors": [0]}, "material": "a"}],
        )


def test_region_box_is_all_or_nothing(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="x, y, width and height"):
        Region.model_validate({"type": "region", "colors": [0], "x": 2})
    box = Region.model_validate(
        {"type": "region", "colors": [0], "x": 2, "y": 2, "width": 8, "height": 4}
    )
    assert box.box == (2, 2, 8, 4)
    assert Region.model_validate({"type": "region", "colors": [0]}).box is None


def test_reference_colors_bounds(tmp_path: Path) -> None:
    data = guided_item(tmp_path / "ref.png")
    data["compose"]["reference"]["colors"] = 1
    with pytest.raises(ValidationError, match="colors"):
        TextureSpec.model_validate(data)
