"""Synthetic reference images for the SPEC-019 tests (no real photos in the repo)."""

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from fixtures.images import circle_mask
from texture_gen.domain.types import RGBAImage

BLUE = (40, 70, 160)
RED = (190, 30, 45)
YELLOW = (240, 200, 40)
REF_SIZE = 64
DISC_RADIUS = 20.0


def disc_on_blue() -> RGBAImage:
    """Opaque 64x64: blue background, red disc (radius 20) and a small yellow square in it."""
    img = np.zeros((REF_SIZE, REF_SIZE, 4), dtype=np.uint8)
    img[..., :3] = BLUE
    img[..., 3] = 255
    img[circle_mask(REF_SIZE, DISC_RADIUS), :3] = RED
    img[28:36, 28:36, :3] = YELLOW
    return img


def save_reference(folder: Path, name: str = "disc.png") -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(disc_on_blue()).save(path)
    return path


def guided_item(path: Path, **material: Any) -> dict[str, Any]:
    """A compose item that follows the disc: ruby from group 0, the yellow core from group 1."""
    ruby = {"color": "ref:0", "shades": 4, "hue_shift": 0.03} | material
    return {
        "name": "disc_gem",
        "kind": "item",
        "mode": "compose",
        "compose": {
            "reference": {"path": str(path), "colors": 3},
            "materials": {"ruby": ruby, "core": {"color": "ref:1", "shades": 2}},
            "layers": [
                {"shape": {"type": "region", "colors": [0, 1]}, "material": "ruby",
                 "shading": "dome"},
                {"shape": {"type": "region", "colors": [1]}, "material": "core"},
            ],
        },
        "post": {"remove_orphans": False},
    }  # fmt: skip
