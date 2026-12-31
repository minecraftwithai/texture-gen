import numpy as np

from texture_gen.domain.types import Face, LightDirection, Mode, RGBAImage, Severity, TextureKind


def test_enum_values_are_the_json_strings() -> None:
    assert [k.value for k in TextureKind] == ["item", "block", "entity", "particle", "gui"]
    assert [m.value for m in Mode] == ["reference", "vanilla", "compose"]
    assert [f.value for f in Face] == ["all", "top", "bottom", "side", "front", "back"]
    assert [d.value for d in LightDirection] == ["top_left", "top", "left"]
    assert [s.value for s in Severity] == ["info", "warning", "error"]


def test_enums_compare_with_strings() -> None:
    assert TextureKind("block") is TextureKind.BLOCK
    assert str(Face.ALL) == "all"


def test_rgba_image_alias_describes_uint8_arrays() -> None:
    img: RGBAImage = np.zeros((16, 16, 4), dtype=np.uint8)
    assert img.dtype == np.uint8
