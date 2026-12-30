"""SPEC-033, SPEC-034 and SPEC-035 through the service: linked parts, coats and webs."""

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from conftest import GoldenCheck
from texture_gen.application import TextureService
from texture_gen.core.compose import compose
from texture_gen.core.compose.web import web_cells
from texture_gen.core.model import resolve_model
from texture_gen.core.model.uv import part_mask
from texture_gen.core.preview.model3d import render_model
from texture_gen.domain.compose import ComposeSpec, Web
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import RGBAImage

LEGEND = {"k": "#14202b", "d": "#2b4a5c", "m": "#3f6c7c", "l": "#5f9aa0", "w": "#e0e4c0"}
PARTS: list[dict[str, Any]] = [
    {
        "name": "body",
        "rotation": [10, 0, 0],
        "cubes": [{"origin": [-4, 0, -6], "size": [8, 8, 12]}],
    },
    {
        "name": "tail",
        "parent": "body",
        "at": [0, 4, 6],
        "cubes": [{"origin": [-3, -3, 0], "size": [6, 6, 7]}],
        "repeat": {"count": 3, "step": [0, 0, 6], "rotation": [15, 0, 0], "end_scale": 0.5},
    },
    {
        "name": "right_leg",
        "parent": "body",
        "at": [4, 2, 0],
        "rotation": [0, 0, 30],
        "mirror_as": "left_leg",
        "cubes": [{"origin": [0, -8, -1], "size": [3, 8, 3]}],
    },
]


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out")


def _spec(layers: list[dict[str, Any]], parts: list[dict[str, Any]] | None = None) -> TextureSpec:
    model = {"parts": parts or PARTS}
    compose = {"model": model, "legend": LEGEND, "layers": layers}
    return TextureSpec.model_validate(
        {"name": "beast", "kind": "entity", "mode": "compose", "seed": 4, "compose": compose}
    )


def _all(tone: str, *parts: str) -> list[dict[str, Any]]:
    shape = {"type": "coat", "pattern": "gradient", "tones": tone}
    return [{"part": part, "shape": shape} for part in parts]


def _pixels(path: Path) -> RGBAImage:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))


def test_a_repeated_part_is_painted_by_its_name(service: TextureService) -> None:
    layers = [*_all("k", "body", "tail", "right_leg"), *_all("w", "tail_2")]
    result = service.generate(_spec(layers))
    assert result.report.passed
    assert result.report.issues == ()
    img = _pixels(result.texture_paths[0])
    assert result.report.spec.compose is not None
    model = result.report.spec.compose.model
    assert isinstance(model, ModelSpec)
    for part in model.parts:
        color = img[part_mask(part, *model.atlas)][:, 0]
        assert set(color) == {0xE0 if part.name == "tail_2" else 0x14}


def test_the_saved_spec_makes_the_same_files(service: TextureService, tmp_path: Path) -> None:
    first = service.generate(_spec(_all("kdm", "body", "tail", "right_leg")))
    saved = first.texture_paths[0].with_name("beast.spec.json").read_text(encoding="utf-8")
    again = TextureService(tmp_path / "again").generate(TextureSpec.model_validate_json(saved))
    assert again.texture_paths[0].read_bytes() == first.texture_paths[0].read_bytes()
    assert first.model_path is not None
    assert again.model_path is not None
    assert again.model_path.read_bytes() == first.model_path.read_bytes()


def test_the_project_keeps_the_links(service: TextureService) -> None:
    result = service.generate(_spec(_all("kdm", "body", "tail", "right_leg")))
    assert result.model_path is not None
    (body,) = json.loads(result.model_path.read_text(encoding="utf-8"))["outliner"]
    held = [child["name"] for child in body["children"] if isinstance(child, dict)]
    assert held == ["tail_1", "right_leg", "left_leg"]


def test_a_mirrored_mob_looks_the_same_on_both_sides() -> None:
    model = resolve_model(ModelSpec.model_validate({"parts": PARTS}))
    layers = [{**layer, "mirror": "x"} for layer in _all("kdmlw", "body", "tail", "right_leg")]
    spec = ComposeSpec.model_validate({"model": model, "legend": LEGEND, "layers": layers})
    atlas = compose(spec, *model.atlas, seed=1, vanilla={}, model=model)
    view = render_model(atlas, model, 0, 0, 4)[..., 3] > 0
    columns = np.flatnonzero(view.any(axis=0))
    body = view[:, columns[0] : columns[-1] + 1]
    assert (body == body[:, ::-1]).mean() > 0.97


def test_an_unknown_part_lists_the_repeated_ones(service: TextureService) -> None:
    with pytest.raises(Exception, match=r"no part 'tial': use one of tail, body, tail_1"):
        service.generate(_spec(_all("k", "tial")))


def test_the_guide_mob_is_whole(service: TextureService) -> None:
    blocks = re.findall(r"```json\n(.*?)```", service.drawing_guide(), flags=re.DOTALL)
    (wyrm,) = [block for block in blocks if '"reef_wyrm"' in block]
    result = service.generate(TextureSpec.model_validate_json(wyrm))
    assert result.report.issues == ()
    assert result.report.passed


@pytest.mark.parametrize(
    ("name", "tones", "extra"),
    [
        ("gradient", "kdmlw", {}),
        ("scales", "kdml", {"size": 6, "toward": "back"}),
        ("plates", "kdml", {"size": 6}),
        ("spots", "kw", {"size": 3, "spacing": 6}),
    ],
)
def test_golden_coats(name: str, tones: str, extra: dict[str, Any], golden: GoldenCheck) -> None:
    box = {"name": "body", "cubes": [{"origin": [-8, 0, -12], "size": [16, 14, 24]}]}
    model = resolve_model(ModelSpec.model_validate({"parts": [box]}))
    layers = [
        *_all("dm", "body"),
        {"part": "body", "shape": {"type": "coat", "pattern": name, "tones": tones, **extra}},
    ]
    spec = ComposeSpec.model_validate({"model": model, "legend": LEGEND, "layers": layers})
    atlas = compose(spec, *model.atlas, seed=1, vanilla={}, model=model)
    golden(f"coat/{name}", render_model(atlas, model, 35, 30, 6))


@pytest.mark.parametrize(
    ("name", "web"),
    [
        (
            "wing",
            {
                "ribs": [[[29, 19], [15, 21], [1, 18]], [[29, 19], [5, 8]], [[29, 19], [17, 1]]],
                "tones": "dmm",
                "rib": "llw",
                "dip": 0.3,
                "edge": "ragged",
            },
        ),
        (
            "leaf",
            {
                "ribs": [[[16, 23], [4, 14]], [[16, 23], [8, 5]], [[16, 23], [16, 1]],
                         [[16, 23], [24, 5]], [[16, 23], [28, 14]]],
                "tones": "mld",
                "rib": "w",
                "dip": 0.15,
            },
        ),
    ],
)  # fmt: skip
def test_golden_webs(name: str, web: dict[str, Any], golden: GoldenCheck) -> None:
    cells = web_cells(Web.model_validate(web), 24, 32)
    img = np.zeros((24, 32, 4), dtype=np.uint8)
    for char, color in LEGEND.items():
        img[cells == char] = [*bytes.fromhex(color[1:]), 255]
    golden(f"web/{name}", img)
