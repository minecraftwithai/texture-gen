"""Export a model and its texture as a Blockbench project (``.bbmodel``, SPEC-021).

The model space is already Blockbench's (SPEC-020), so no axis is converted. Every part becomes a
group at the root of the outliner, every box a cube with Minecraft's box UV.
"""

import base64
import uuid
from typing import Any

from texture_gen.core.model.uv import face_rects
from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec

FORMAT_VERSION = "5.0"
MODEL_FORMAT = "modded_entity"
_NAMESPACE = uuid.UUID("6f2b4c1e-8d4a-4b8e-9f62-1c3a7e5d2b90")
_BB_FACES: dict[CubeFace, str] = {
    CubeFace.FRONT: "north",
    CubeFace.BACK: "south",
    CubeFace.RIGHT: "east",
    CubeFace.LEFT: "west",
    CubeFace.TOP: "up",
    CubeFace.BOTTOM: "down",
}


def _uuid(*names: object) -> str:
    return str(uuid.uuid5(_NAMESPACE, "/".join(str(n) for n in names)))


def _cube(name: str, cube: CubeSpec, pivot: list[float], key: str) -> dict[str, Any]:
    x, y, z = cube.origin
    w, h, d = cube.size
    faces = {
        _BB_FACES[face]: {"uv": [u, v, u + fw, v + fh], "texture": 0}
        for face, (u, v, fw, fh) in face_rects(cube).items()
    }
    return {
        "name": name,
        "type": "cube",
        "uuid": key,
        "box_uv": True,
        "from": [x, y, z],
        "to": [x + w, y + h, z + d],
        "origin": pivot,
        "rotation": [0, 0, 0],
        "uv_offset": list(cube.layout),
        "mirror_uv": cube.mirror,
        "inflate": cube.inflate,
        "faces": faces,
    }


def to_bbmodel(model: ModelSpec, texture_png: bytes, name: str) -> dict[str, Any]:
    """The Blockbench project of a placed model painted with ``texture_png``.

    Args:
        model: The model, with every ``uv`` and the atlas size set.
        texture_png: The atlas as PNG bytes; it is embedded as a data URL.
        name: Project and texture name.

    Returns:
        The JSON of the ``.bbmodel`` (dump it with sorted keys for stable bytes); the same
        inputs give the same JSON (UUIDs come from the names).
    """
    height, width = model.atlas
    elements: list[dict[str, Any]] = []
    outliner: list[dict[str, Any]] = []
    for part in model.parts:
        pivot = list(part.pivot)
        children = []
        for index, cube in enumerate(part.cubes):
            key = _uuid(name, part.name, index)
            label = part.name if len(part.cubes) == 1 else f"{part.name}_{index}"
            elements.append(_cube(label, cube, pivot, key))
            children.append(key)
        outliner.append(
            {
                "name": part.name,
                "uuid": _uuid(name, part.name),
                "origin": pivot,
                "rotation": list(part.rotation),
                "export": True,
                "isOpen": True,
                "visibility": True,
                "children": children,
            }
        )
    source = "data:image/png;base64," + base64.b64encode(texture_png).decode("ascii")
    return {
        "meta": {"format_version": FORMAT_VERSION, "model_format": MODEL_FORMAT, "box_uv": True},
        "name": name,
        "model_identifier": name,
        "resolution": {"width": width, "height": height},
        "elements": elements,
        "outliner": outliner,
        "textures": [
            {
                "name": f"{name}.png",
                "id": "0",
                "uuid": _uuid(name, "texture"),
                "width": width,
                "height": height,
                "uv_width": width,
                "uv_height": height,
                "render_mode": "default",
                "source": source,
            }
        ],
    }
