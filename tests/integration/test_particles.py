"""SPEC-040: particles, from the drawing to the files of the mod."""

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
from texture_gen.application import TextureService
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameTarget
from texture_gen.infra.vanilla import VanillaLibrary

GAME = Path(os.environ.get("TEXGEN_TEST_1_20_1", "/nonexistent"))
LEGEND = {"w": "#f4fff0", "l": "#a8f59a", "g": "#4fd06a", "n": "#e0e0e0"}


def _grid(*rows: str) -> list[dict[str, Any]]:
    return [{"shape": {"type": "grid", "rows": list(rows), "x": 2, "y": 2}}]


BIG = _grid(".ll.", "lwwl", "lwwl", ".ll.")
MID = _grid("....", ".wl.", ".lg.")
SMALL = _grid("....", ".gg.")
MOTION: dict[str, Any] = {
    "emitter": {"shape": "ring", "size": [1.5, 0, 1.5], "count": 3, "every": 3},
    "direction": "up",
    "swirl": 8,
    "glow": True,
}


def _particle(name: str = "spark", *frames: Any, **more: Any) -> dict[str, Any]:
    drawing = {"layers": more.pop("layers")} if "layers" in more else {}
    return {
        "name": name,
        "kind": "particle",
        "mode": "compose",
        "compose": {"legend": LEGEND, **drawing},
        "particle": {"frames": list(frames), **more},
    }


SPARK = _particle("spark", BIG, MID, SMALL, motion=MOTION)


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out", target=GameTarget(version="1.20.1", loader="forge"))


@pytest.fixture
def mod(tmp_path: Path) -> Path:
    (tmp_path / "mod/src/main/resources").mkdir(parents=True)
    return tmp_path / "mod"


def _make(service: TextureService, data: dict[str, Any]) -> TextureResult:
    return service.generate(TextureSpec.model_validate(data))


def _export(service: TextureService, name: str, mod: Path) -> tuple[dict[str, Path], list[str]]:
    notes = service.export_texture(name, ExportSpec(modid="magi", root=mod)).notes
    assets = mod / "src/main/resources/assets/magi"
    return {str(p.relative_to(assets)): p for p in assets.rglob("*") if p.is_file()}, list(notes)


def _pixels(path: Path) -> Any:
    return np.asarray(Image.open(path).convert("RGBA"))


def _codes(result: TextureResult) -> set[str]:
    return {issue.code for issue in result.report.issues}


# --- CA1 -------------------------------------------------------------------------------------
def test_several_frames_in_order(service: TextureService, mod: Path) -> None:
    made = _make(service, SPARK)
    assert _pixels(made.texture_paths[0]).shape == (8, 8, 4)
    files, notes = _export(service, "spark", mod)
    assert set(files) == {
        "particles/spark.json",
        "particle_motion/spark.json",
        *(f"textures/particle/spark_{i}.png" for i in range(3)),
    }
    listed = json.loads(files["particles/spark.json"].read_text())
    assert listed == {"textures": ["magi:spark_0", "magi:spark_1", "magi:spark_2"]}
    painted = [
        (_pixels(files[f"textures/particle/spark_{i}.png"])[..., 3] > 0).sum() for i in range(3)
    ]
    assert painted == [12, 4, 2]
    assert any("ignores particle_motion/spark.json" in note for note in notes)


def test_one_frame_keeps_the_name(service: TextureService, mod: Path) -> None:
    for name, data in (
        ("layers", _particle("layers", layers=BIG)),
        ("frame", _particle("frame", BIG)),
        ("bare", {k: v for k, v in _particle("bare", layers=BIG).items() if k != "particle"}),
    ):
        _make(service, data)
        files, _ = _export(service, name, mod)
        assert json.loads(files[f"particles/{name}.json"].read_text()) == {
            "textures": [f"magi:{name}"]
        }
        assert (_pixels(files[f"textures/particle/{name}.png"])[..., 3] > 0).sum() == 12
        assert f"particle_motion/{name}.json" not in files


def test_the_motion_goes_to_the_mod(service: TextureService, mod: Path) -> None:
    _make(service, SPARK)
    files, _ = _export(service, "spark", mod)
    numbers = json.loads(files["particle_motion/spark.json"].read_text())
    assert numbers["format"] == 1
    assert numbers["emitter"] == MOTION["emitter"]
    assert numbers["swirl"] == 8
    assert numbers["alpha"] == [[0, 1], [1, 0]]


def test_frames_go_over_the_common_layers(service: TextureService, mod: Path) -> None:
    dot = _grid("n")
    dot[0]["shape"] |= {"x": 0, "y": 0}
    _make(service, _particle("spark", MID, SMALL, layers=dot))
    files, _ = _export(service, "spark", mod)
    for i in range(2):
        assert _pixels(files[f"textures/particle/spark_{i}.png"])[0, 0, 3] == 255


def test_a_patch_reaches_the_first_frame(service: TextureService, mod: Path) -> None:
    made = _make(service, SPARK)
    service.patch(made.texture_paths[0], [PixelEdit(x=0, y=0, color="#ffffff")])
    files, _ = _export(service, "spark", mod)
    assert _pixels(files["textures/particle/spark_0.png"])[0, 0, 3] == 255


# --- CA3 -------------------------------------------------------------------------------------
def test_the_same_spec_gives_the_same_gif(tmp_path: Path) -> None:
    made = [_make(TextureService(tmp_path / name), SPARK) for name in ("a", "b")]
    first, again = (one.animation_path for one in made)
    assert first is not None
    assert again is not None
    assert first.read_bytes() == again.read_bytes()
    other = {**SPARK, "particle": {**SPARK["particle"], "seed": 7}}
    changed = _make(TextureService(tmp_path / "c"), other).animation_path
    assert changed is not None
    assert changed.read_bytes() != first.read_bytes()


def test_golden_effect(service: TextureService, golden: GoldenCheck) -> None:
    golden("preview/particle_effect", _pixels(_make(service, SPARK).preview_paths[0]))


# --- CA6 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("motion", "code"),
    [
        ({"blend": "additive", "alpha": [[0, 0.2]]}, "PARTICLE_DIM"),
        ({"emitter": {"count": 101}}, "PARTICLE_COUNT"),
        ({"speed": [1, 1]}, "PARTICLE_FAR"),
        ({"tint": [[0, "#ff0000"]]}, "PARTICLE_TINT"),
        ({"lifetime": [50, 300]}, "PARTICLE_LONG"),
    ],
)
def test_warnings(service: TextureService, motion: dict[str, Any], code: str) -> None:
    assert _codes(_make(service, _particle("spark", BIG, motion=motion))) == {code}


def test_light_gray_takes_a_tint(service: TextureService) -> None:
    gray = _grid("nn", "nn")
    motion = {"tint": [[0, "#ff4000"]], "glow": True}
    assert not _codes(_make(service, _particle("spark", gray, motion=motion)))


@pytest.mark.skipif(not GAME.is_file(), reason="needs the 1.20.1 jar")
def test_the_flame_of_the_game_has_no_warning(tmp_path: Path, mod: Path) -> None:
    service = TextureService(
        tmp_path / "out",
        vanilla=VanillaLibrary(GAME.parents[2], tmp_path / "cache"),
        target=GameTarget(version="1.20.1", loader="forge"),
    )
    drawing = [{"shape": {"type": "sprite", "name": "particle/flame"}}]
    motion = {"scale": [[0, 0.5], [1, 0.25]], "glow": True, "direction": "up"}
    flame = _particle("flame", layers=drawing, motion=motion)
    assert not _codes(_make(service, flame))
    files, _ = _export(service, "flame", mod)
    assert "textures/particle/flame.png" in files


# --- Errors ----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"kind": "item"}, "'particle' is only for kind='particle'"),
        ({"mode": "reference", "reference": {"path": "a.png"}}, "drawn with mode='compose'"),
        (
            {"compose": {"model": "zombie", "layers": BIG, "legend": LEGEND}},
            "is flat: remove compose.model",
        ),
        (
            {"animation": {"frames": [{"layers": BIG}, {"layers": MID}]}},
            "use particle.frames and 'motion'",
        ),
        ({"particle": {}}, "layers"),
    ],
)
def test_errors_say_what_to_change(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError) as caught:
        TextureSpec.model_validate({**SPARK, **change})
    assert message in str(caught.value)


# --- CA7 -------------------------------------------------------------------------------------
@pytest.mark.perf
def test_a_hundred_particles_for_five_seconds(service: TextureService) -> None:
    motion = {
        "emitter": {"shape": "sphere", "size": [2, 2, 2], "count": 5, "every": 2},
        "lifetime": [40, 40],
        "speed": [0.01, 0.03],
    }
    start = time.perf_counter()
    result = _make(service, _particle("spark", BIG, MID, motion=motion))
    assert time.perf_counter() - start < 5
    assert result.animation_path is not None
