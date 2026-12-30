"""A made-up Blockbench project with everything the importer has to deal with (SPEC-030)."""

import base64
import json
from pathlib import Path
from typing import Any

import numpy as np

from helpers.vanilla import png_bytes
from texture_gen.domain.types import RGBAImage

FACES = ("north", "south", "east", "west", "up", "down")


def painted(width: int = 64, height: int = 32) -> RGBAImage:
    """An atlas where every pixel tells its place: blocks of 8 pixels, each half another tone."""
    img = np.zeros((height, width, 4), dtype=np.uint8)
    ys, xs = np.mgrid[0:height, 0:width]
    img[..., 0], img[..., 1], img[..., 2] = xs // 8 * 30, ys // 8 * 60, (xs % 8 > 3) * 90 + 60
    img[..., 3] = 255
    return img


def data_url(img: RGBAImage) -> str:
    return "data:image/png;base64," + base64.b64encode(png_bytes(img)).decode()


def box(key: str, low: list[float], high: list[float], uv: list[int], **extra: Any) -> Any:
    """A box with Minecraft's layout."""
    faces = {name: {"uv": [0, 0, 1, 1], "texture": 0} for name in FACES}
    data = {"uuid": key, "name": key, "type": "cube", "box_uv": True, "uv_offset": uv}
    return {**data, "from": low, "to": high, "faces": faces, **extra}


def free_box(
    key: str, low: list[float], high: list[float], faces: dict[str, Any], **extra: Any
) -> Any:
    """A box with its own UV per face."""
    own = {name: {"texture": 0, **data} for name, data in faces.items()}
    data = {"uuid": key, "name": key, "type": "cube", "box_uv": False}
    return {**data, "from": low, "to": high, "faces": own, **extra}


def group(key: str, name: str, children: list[Any], **extra: Any) -> dict[str, Any]:
    return {"uuid": key, "name": name, "origin": [0, 0, 0], "children": children, **extra}


def project(elements: list[Any], outliner: list[Any], **extra: Any) -> dict[str, Any]:
    data = {
        "meta": {"format_version": "5.0", "model_format": "modded_entity", "box_uv": True},
        "name": "thing",
        "resolution": {"width": 64, "height": 32},
        "elements": elements,
        "outliner": outliner,
        "textures": [{"name": "thing.png", "id": "0", "source": data_url(painted())}],
        "animations": [{"name": "walk", "length": 1}],
    }
    return {**data, **extra}


def write(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path
