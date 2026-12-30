"""SPEC-027: see-through pixels, from the legend to the PNG and the previews."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from helpers.vanilla import fake_glass, install
from texture_gen.application import TextureService
from texture_gen.core.preview.model3d import draw_points, render_model
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.infra.vanilla import VanillaLibrary

GLASS = {"f": "#99333380", "g": "#7fd6ff66"}


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    install(tmp_path / "mc", "1.0", "2020-01-01T00:00:00+00:00")
    return TextureService(
        tmp_path / "out", vanilla=VanillaLibrary(tmp_path / "mc", tmp_path / "cache")
    )


def _spec(compose: dict[str, Any], kind: str = "block", **extra: Any) -> TextureSpec:
    return TextureSpec.model_validate(
        {"name": "glass", "kind": kind, "mode": "compose", "compose": compose, **extra}
    )


def _pane() -> list[str]:
    return ["f" * 16, *["f" + "g" * 14 + "f"] * 14, "f" * 16]


def _read(path: Path) -> RGBAImage:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))


@pytest.mark.parametrize(
    "post", [{}, {"remove_orphans": True, "tiling": "seamless"}, {"clamp": False}]
)
def test_legend_alpha_reaches_the_png(service: TextureService, post: dict[str, Any]) -> None:
    compose = {"legend": GLASS, "layers": [{"shape": {"type": "grid", "rows": _pane()}}]}
    result = service.generate(_spec(compose, post=post))
    img = _read(result.texture_paths[0])
    assert tuple(img[0, 0]) == (0x99, 0x33, 0x33, 0x80)
    assert tuple(img[8, 8]) == (0x7F, 0xD6, 0xFF, 0x66)
    assert result.report.metrics.palette_compliance == 1
    assert result.report.metrics.color_count == 2


def test_see_through_paint_replaces_what_is_below(service: TextureService) -> None:
    compose = {
        "legend": GLASS | {"k": "#202020"},
        "layers": [
            {"shape": {"type": "grid", "rows": ["k" * 16] * 16}},
            {"shape": {"type": "grid", "rows": ["g"], "x": 3, "y": 3}},
        ],
    }
    img = _read(service.generate(_spec(compose)).texture_paths[0])
    assert tuple(img[3, 3]) == (0x7F, 0xD6, 0xFF, 0x66)


def test_every_shade_of_a_material_keeps_its_alpha(service: TextureService) -> None:
    compose = {
        "materials": {"ghost": {"color": "#dfe8ff80", "pattern": "noise"}},
        "layers": [{"shape": {"type": "ellipse", "cx": 8, "cy": 8, "rx": 6, "ry": 6}}],
    }
    compose["layers"][0] |= {"material": "ghost", "shading": "dome"}  # type: ignore[index]
    result = service.generate(_spec(compose, "item", post={"outline": "none"}))
    img = _read(result.texture_paths[0])
    assert set(np.unique(img[..., 3]).tolist()) == {0, 0x80}
    assert result.report.metrics.color_count is not None
    assert result.report.metrics.color_count > 1
    outlined = _read(service.generate(_spec(compose, "item")).texture_paths[0])
    assert set(np.unique(outlined[..., 3]).tolist()) == {0, 0x80}


def test_a_game_texture_keeps_its_alpha(service: TextureService) -> None:
    shape = {"type": "sprite", "name": "block/red_stained_glass"}
    result = service.generate(_spec({"layers": [{"shape": shape}]}))
    np.testing.assert_array_equal(_read(result.texture_paths[0]), fake_glass())
    drawing = service.vanilla_texture("block/red_stained_glass").drawing
    assert drawing is not None
    assert {color.rgba[3] for color in drawing.legend.values()} == {102, 191}


def test_patch_with_alpha(service: TextureService) -> None:
    compose = {"legend": GLASS, "layers": [{"shape": {"type": "grid", "rows": _pane()}}]}
    path = service.generate(_spec(compose)).texture_paths[0]
    edit = PixelEdit.model_validate({"x": 1, "y": 1, "color": "#01020304"})
    result = service.patch(path, [edit])
    assert tuple(_read(path)[1, 1]) == (1, 2, 3, 4)
    assert "FAINT_PIXELS" in {issue.code for issue in result.report.issues}


# --- previews --------------------------------------------------------------------------------
def test_points_are_mixed_with_what_is_behind() -> None:
    points = np.array([[0.0, 0, 1], [0, 0, 0], [5, 0, 0]])  # smaller z is closer to the viewer
    colors = np.array([[200, 0, 0, 255], [0, 0, 200, 128], [0, 0, 200, 128]], dtype=np.uint8)
    img = draw_points(points, colors, 0, 0, 1)
    painted = {tuple(int(v) for v in c) for c in img[img[..., 3] > 0]}
    assert painted == {(100, 0, 100, 255), (0, 0, 200, 128)}


def test_a_solid_point_in_front_hides_a_see_through_one() -> None:
    points = np.array([[0.0, 0, 0], [0, 0, 1]])
    colors = np.array([[200, 0, 0, 255], [0, 0, 200, 128]], dtype=np.uint8)
    img = draw_points(points, colors, 0, 0, 1)
    assert [tuple(int(v) for v in c) for c in img[img[..., 3] > 0]] == [(200, 0, 0, 255)]


def test_a_ghost_shows_what_is_inside_it() -> None:
    model = ModelSpec.model_validate(
        {
            "texture_width": 64,
            "texture_height": 32,
            "parts": [
                {"name": "core", "cubes": [{"origin": [-2, 2, -2], "size": [4, 4, 4]}]},
                {
                    "name": "shell",
                    "cubes": [{"origin": [-4, 0, -4], "size": [8, 8, 8], "uv": [16, 0]}],
                },
            ],
        }
    )
    core = model.parts[0].cubes[0].model_copy(update={"uv": (0, 0)})
    parts = (model.parts[0].model_copy(update={"cubes": (core,)}), model.parts[1])
    model = model.model_copy(update={"parts": parts})
    atlas = np.zeros((32, 64, 4), dtype=np.uint8)
    atlas[:, :16] = (250, 0, 0, 255)
    atlas[:, 16:] = (0, 0, 250, 128)
    img = render_model(atlas, model, 0, 0, 4)
    middle, corner = img[img.shape[0] // 2, img.shape[1] // 2], img[5, 5]
    assert middle[0] > 80
    assert middle[2] > 80
    assert middle[3] == 255
    assert (corner[0], corner[3]) == (0, 128)


@pytest.mark.parametrize("alpha", ["ff", "80"])
def test_held_glass_lets_the_background_through(service: TextureService, alpha: str) -> None:
    compose = {
        "legend": {"g": f"#ff0000{alpha}"},
        "layers": [{"shape": {"type": "grid", "rows": ["g" * 12] * 12, "x": 2, "y": 2}}],
    }
    result = service.generate(_spec(compose, "item", in_hand="generated"))
    preview = _read(result.preview_paths[0])
    pure = np.all(preview[..., :3] == (255, 0, 0), axis=-1).sum()
    assert (pure > 2000) == (alpha == "ff")
