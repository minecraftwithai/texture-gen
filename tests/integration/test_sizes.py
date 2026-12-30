"""SPEC-026: textures of any size."""

import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from helpers.sprite import enlarged
from texture_gen.application import TextureService
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Severity
from texture_gen.infra.image_io import save_png


def _spec(kind: str, size: int, **extra: Any) -> TextureSpec:
    ball = {"type": "ellipse", "cx": size / 2, "cy": size / 2, "rx": size / 2.6, "ry": size / 2.6}
    layers = [{"material": "stone"}] if kind == "block" else []
    data = {
        "name": "ball",
        "kind": kind,
        "mode": "compose",
        "size": size,
        "in_hand": "generated" if kind == "item" else None,
        "compose": {
            "materials": {"stone": {"color": "#7a7a7a", "pattern": "noise"}},
            "layers": [*layers, {"shape": ball, "material": "stone", "shading": "dome"}],
        },
    }
    return TextureSpec.model_validate(data | extra)


@pytest.mark.parametrize("kind", ["item", "block"])
@pytest.mark.parametrize("size", [16, 24, 48, 128, 256])
def test_any_size_comes_out_with_a_preview(tmp_path: Path, kind: str, size: int) -> None:
    result = TextureService(tmp_path).generate(_spec(kind, size))
    with Image.open(result.texture_paths[0]) as img:
        assert img.size == (size, size)
    with Image.open(result.preview_paths[0]) as img:
        assert max(img.size) <= 1024


@pytest.mark.parametrize(
    ("kind", "size", "severity"),
    [
        ("item", 16, None),
        ("item", 32, None),
        ("item", 64, Severity.INFO),
        ("block", 64, None),
        ("block", 48, Severity.INFO),
        ("block", 24, Severity.WARNING),
        ("item", 24, Severity.INFO),
        ("item", 256, Severity.WARNING),
    ],
)
def test_unusual_sizes_are_pointed_out(
    tmp_path: Path, kind: str, size: int, severity: Severity | None
) -> None:
    report = TextureService(tmp_path).generate(_spec(kind, size)).report
    found = [issue for issue in report.issues if issue.code == "UNUSUAL_SIZE"]
    assert [issue.severity for issue in found] == ([] if severity is None else [severity])
    if found:
        assert "16x16, 32x32" in found[0].message
        assert found[0].hint is not None
        assert "Set size=" in found[0].hint
    assert report.passed


def _large_drawing(side: int = 100) -> np.ndarray:
    rng = np.random.default_rng(5)
    colors = np.array([[40, 20, 25], [120, 70, 50], [200, 160, 120], [90, 130, 60]], dtype=np.uint8)
    yy, xx = np.mgrid[0:side, 0:side]
    inside = (yy - side / 2 + 0.5) ** 2 + (xx - side / 2 + 0.5) ** 2 <= (side / 2) ** 2
    img = np.zeros((side, side, 4), dtype=np.uint8)
    img[inside, :3] = colors[rng.integers(0, 4, (side, side))][inside]
    img[inside, 3] = 255
    return img


def test_a_drawing_of_100_pixels_is_imported(tmp_path: Path) -> None:
    drawing = _large_drawing()
    save_png(enlarged(drawing, 5.0), tmp_path / "big.png")
    save_png(drawing, tmp_path / "real.png")
    service = TextureService(tmp_path / "out")
    for name in ("big", "real"):
        (sprite,) = service.import_pixel_art(tmp_path / f"{name}.png", name).sprites
        assert (sprite.width, sprite.height) == (100, 100)
        legend = {key: color.rgba for key, color in sprite.legend.items()} | {".": (0, 0, 0, 0)}
        read = np.array([[legend[c] for c in row] for row in sprite.rows], dtype=np.uint8)
        np.testing.assert_array_equal(read, drawing)


def test_a_large_model_gets_a_larger_atlas(tmp_path: Path) -> None:
    boxes = [{"origin": [40 * i, 0, 0], "size": [40, 60, 30]} for i in range(6)]
    spec = TextureSpec.model_validate(
        {
            "name": "giant",
            "kind": "entity",
            "mode": "compose",
            "compose": {
                "materials": {"skin": {"color": "#6a8a50"}},
                "model": {"parts": [{"name": "body", "cubes": boxes}]},
                "layers": [{"part": "body", "material": "skin"}],
            },
        }
    )
    result = TextureService(tmp_path).generate(spec)
    with Image.open(result.texture_paths[0]) as img:
        assert img.size == (512, 256)


@pytest.mark.perf
def test_a_512_pixel_item_under_ten_seconds(tmp_path: Path) -> None:
    start = time.perf_counter()
    TextureService(tmp_path).generate(_spec("item", 512))
    assert time.perf_counter() - start < 10
