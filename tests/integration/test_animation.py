"""SPEC-029: animated textures from the spec to the files."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from helpers.vanilla import DEFAULT_TEXTURES, fake_animation, install, jar_bytes
from texture_gen.application import TextureService
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face
from texture_gen.errors import GenerationError, SpecError
from texture_gen.infra.image_io import load_image
from texture_gen.infra.vanilla import VanillaLibrary

LEGEND = {"s": "#5a5a60", "t": "#6c6c74", "g": "#7a4fd0", "h": "#c9b0ff"}
BASE = {"shape": {"type": "grid", "rows": [("sstt" * 4), ("ttss" * 4)] * 8}}
SPOT = {"shape": {"type": "grid", "x": 6, "y": 6, "rows": ["gggg"] * 4}}
LIT = {"shape": {"type": "grid", "x": 6, "y": 6, "rows": ["hhhh"] * 4}}


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    game = tmp_path / "game"
    install(game, "1.21.4", "2024-12-03T10:00:00+00:00", data=jar_bytes())
    return TextureService(tmp_path / "out", vanilla=VanillaLibrary(game, tmp_path / "cache"))


def _spec(animation: Any, **changes: Any) -> TextureSpec:
    data = {
        "name": "rune",
        "kind": "block",
        "mode": "compose",
        "compose": {"legend": LEGEND, "layers": [BASE, SPOT]},
        "animation": animation,
    }
    return TextureSpec.model_validate({**data, **changes})


def _meta(texture: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(texture.with_name(texture.name + ".mcmeta").read_text())
    return data


def test_drawn_frames_are_stacked_in_order(service: TextureService) -> None:
    frames = [{}, {"layers": [LIT], "time": 6}]
    result = service.generate(_spec({"frames": frames, "frametime": 3}))
    (texture,) = result.texture_paths
    strip = load_image(texture)
    assert strip.shape == (32, 16, 4)
    still = load_image(service.generate(_spec(None, name="still")).texture_paths[0])
    np.testing.assert_array_equal(strip[:16], still)
    assert tuple(strip[24, 8, :3]) == (0xC9, 0xB0, 0xFF)
    np.testing.assert_array_equal(strip[16:22], still[:6])
    assert _meta(texture) == {"animation": {"frametime": 3, "frames": [0, {"index": 1, "time": 6}]}}


def test_a_frame_can_replace_the_drawing(service: TextureService) -> None:
    frames = [{}, {"layers": [LIT], "replace": True}]
    result = service.generate(_spec({"frames": frames}, kind="item"))
    second = load_image(result.texture_paths[0])[16:]
    assert (second[..., 3] > 0).sum() == 16


def test_frames_can_use_sprites(service: TextureService) -> None:
    sword = {"shape": {"type": "sprite", "name": "item/diamond_sword"}}
    spec = _spec({"frames": [{}, {"layers": [sword], "replace": True}]}, kind="item")
    second = load_image(service.generate(spec).texture_paths[0])[16:]
    np.testing.assert_array_equal(second, DEFAULT_TEXTURES["item/diamond_sword"]())


def test_the_gif_lasts_as_long_as_the_game(service: TextureService) -> None:
    effects = [{"type": "pulse", "colors": ["g"], "amount": 0.3}]
    for extra in ({}, {"interpolate": True}):
        result = service.generate(_spec({"effects": effects, "count": 4, "frametime": 5, **extra}))
        assert result.animation_path is not None
        with Image.open(result.animation_path) as gif:
            total = 0
            for index in range(gif.n_frames):  # type: ignore[attr-defined]
                gif.seek(index)
                total += gif.info["duration"]
            assert gif.info["loop"] == 0
        assert total == 4 * 5 * 50
    preview = load_image(result.preview_paths[0])
    still = load_image(service.generate(_spec(None, name="still")).preview_paths[0])
    assert preview.shape[0] > still.shape[0] + 96


def test_only_the_faces_that_change_are_animated(service: TextureService) -> None:
    compose = {"legend": LEGEND, "faces": {"all": [BASE], "front": [BASE, SPOT]}}
    animation = {"effects": [{"type": "pulse", "colors": ["g"]}]}
    result = service.generate(_spec(animation, compose=compose))
    sizes = {path.name: load_image(path).shape[0] for path in result.texture_paths}
    assert sizes == {"rune.png": 16, "rune_front.png": 128}
    folder = result.texture_paths[0].parent
    assert [p.name for p in folder.glob("*.mcmeta")] == ["rune_front.png.mcmeta"]


def test_a_still_version_leaves_no_timing_behind(service: TextureService) -> None:
    animated = service.generate(_spec({"effects": [{"type": "pulse"}]}))
    folder = animated.texture_paths[0].parent
    assert (folder / "rune.gif").is_file()
    result = service.generate(_spec(None))
    assert result.animation_path is None
    assert not list(folder.glob("*.mcmeta"))
    assert not (folder / "rune.gif").exists()


def test_recoloring_keeps_the_frames_and_timing_of_the_game(service: TextureService) -> None:
    data: dict[str, Any] = {
        "name": "red_lantern",
        "kind": "block",
        "mode": "vanilla",
        "vanilla": {
            "texture": "block/sea_lantern",
            "base": "block/stone",
            "recolor": [{"to": "#d01c3a"}],
        },
    }
    first = {**data["vanilla"], "base": "block/diamond_ore"}  # the first frame is plain stone
    still = service.generate(TextureSpec.model_validate(data | {"name": "s", "vanilla": first}))
    assert [i.code for i in still.report.issues if i.code == "STILL_FRAME"] == ["STILL_FRAME"]
    result = service.generate(TextureSpec.model_validate(data | {"animation": "vanilla"}))
    strip, game = load_image(result.texture_paths[0]), fake_animation()
    assert strip.shape == game.shape
    np.testing.assert_array_equal(strip[:16], game[:16])
    changed = (strip != game).any(axis=-1)
    assert changed[16:].sum() == 12
    assert _meta(result.texture_paths[0]) == {
        "animation": {"frametime": 5, "frames": [0, {"index": 1, "time": 9}]}
    }
    assert "STILL_FRAME" not in {i.code for i in result.report.issues}
    assert service.vanilla_texture("block/sea_lantern").frames == 2


def test_a_still_game_texture_cannot_keep_its_frames(service: TextureService) -> None:
    vanilla = {"texture": "block/stone", "recolor": [{"source": "#7f7f7f", "to": "#d01c3a"}]}
    spec = _spec("vanilla", mode="vanilla", compose=None, vanilla=vanilla)
    with pytest.raises(GenerationError, match="does not animate 'block/stone'"):
        service.generate(spec)


def test_patching_edits_every_frame_and_the_spec_replays_it(service: TextureService) -> None:
    result = service.generate(_spec({"effects": [{"type": "scroll", "y": 1}], "count": 4}))
    texture = result.texture_paths[0]
    edit = PixelEdit.model_validate({"x": 0, "y": 0, "color": "#ff0000"})
    patched = service.patch(texture, [edit])
    strip = load_image(patched.texture_paths[0])
    for index in range(4):
        assert tuple(strip[index * 16 + index * 4, 0, :3]) == (255, 0, 0)
    assert patched.report.spec is not None
    assert patched.report.spec.edits[Face.ALL] == (edit,)
    before = texture.read_bytes()
    saved = TextureSpec.model_validate_json((texture.parent / "rune.spec.json").read_text())
    again = service.generate(saved)
    assert again.texture_paths[0].read_bytes() == before
    with pytest.raises(SpecError):
        service.patch(texture, [PixelEdit.model_validate({"x": 0, "y": 20, "color": "#ff0000"})])


def test_the_largest_sheet_fits(service: TextureService) -> None:
    faces = {face: [BASE, SPOT] for face in ("top", "bottom", "side", "front", "back")}
    spec = _spec(
        {"effects": [{"type": "pulse"}]},
        compose={"legend": LEGEND, "faces": faces},
        compare_with="block/stone",
    )
    assert service.generate(spec).preview_paths[0].is_file()


@pytest.mark.parametrize(
    ("animation", "code"),
    [
        ({"frames": [{}, {}]}, "SAME_FRAMES"),
        ({"effects": [{"type": "pulse"}], "count": 80}, "LONG_ANIMATION"),
    ],
)
def test_the_report_warns_about_the_animation(
    service: TextureService, animation: Any, code: str
) -> None:
    assert code in {issue.code for issue in service.generate(_spec(animation)).report.issues}


def test_issues_say_in_which_frames_they_appear(service: TextureService) -> None:
    dot = {"shape": {"type": "grid", "x": 1, "y": 1, "rows": ["h"]}}
    result = service.generate(_spec({"frames": [{}, {"layers": [dot]}, {}]}))
    (orphan,) = [issue for issue in result.report.issues if issue.code == "ORPHANS"]
    assert orphan.message.endswith("(frame 1)")


@pytest.mark.parametrize(
    ("effect", "message"),
    [
        ({"type": "pulse", "colors": ["h"]}, "no pixel has the colors"),
        ({"type": "pulse", "faces": ["front"]}, "this texture has 'all'"),
    ],
)
def test_an_effect_that_does_nothing_is_an_error(
    service: TextureService, effect: dict[str, Any], message: str
) -> None:
    with pytest.raises(GenerationError, match=message):
        service.generate(_spec({"effects": [effect]}))
