"""Export a model and its texture as a Blockbench project (``.bbmodel``, SPEC-021).

The model space is already Blockbench's (SPEC-020), so no axis is converted. Every part becomes a
group, inside the group of its ``parent`` (SPEC-033), and every box a cube with Minecraft's box UV
(or its own UV per face, when it was imported with one). An imported project is written back over
the original.
"""

import base64
import uuid
from collections.abc import Mapping
from typing import Any

from texture_gen.core.model.uv import face_uv
from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec

FORMAT_VERSION = "5.0"
MODEL_FORMAT = "modded_entity"
_NAMESPACE = uuid.UUID("6f2b4c1e-8d4a-4b8e-9f62-1c3a7e5d2b90")
BB_FACES: dict[CubeFace, str] = {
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
    own = face_uv(cube)
    faces: dict[str, Any] = {}
    for face, bb_name in BB_FACES.items():
        if face in own:
            faces[bb_name] = {"uv": list(own[face].uv), "texture": 0}
            if own[face].rotation:
                faces[bb_name]["rotation"] = own[face].rotation
        else:
            faces[bb_name] = {"uv": [0, 0, 0, 0], "texture": 0 if cube.faces is None else None}
    return {
        "name": name,
        "type": "cube",
        "uuid": key,
        "box_uv": cube.faces is None,
        "from": [x, y, z],
        "to": [x + w, y + h, z + d],
        "origin": pivot,
        "rotation": [0, 0, 0],
        "uv_offset": [0, 0] if cube.faces is not None else list(cube.layout),
        "mirror_uv": cube.mirror,
        "inflate": cube.inflate,
        "faces": faces,
    }


def _data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def with_texture(project: dict[str, Any], index: int, png: bytes) -> dict[str, Any]:
    """An imported project with one of its textures painted again; everything else is kept.

    Args:
        project: The JSON of the original ``.bbmodel``.
        index: Which of its textures.
        png: The new texture, of the same size.
    """
    textures = list(project.get("textures") or [{"name": "texture.png", "id": "0"}])
    painted = {**textures[index], "source": _data_url(png)}
    for stale in ("layers", "layers_enabled", "relative_path", "path", "saved"):
        painted.pop(stale, None)  # they would bring the old pixels back
    textures[index] = painted
    return {**project, "textures": textures}


def to_bbmodel(
    model: ModelSpec, texture_png: bytes, name: str, names: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """The Blockbench project of a placed model painted with ``texture_png``.

    Args:
        model: The model, with every ``uv`` and the atlas size set.
        texture_png: The atlas as PNG bytes; it is embedded as a data URL.
        name: Project and texture name.
        names: Other names for the groups of some parts.

    Returns:
        The JSON of the ``.bbmodel`` (dump it with sorted keys for stable bytes); the same
        inputs give the same JSON (UUIDs come from the names).
    """
    height, width = model.atlas
    elements: list[dict[str, Any]] = []
    groups: dict[str, dict[str, Any]] = {}
    for part in model.parts:
        pivot = list(part.pivot)
        children: list[Any] = []
        for index, cube in enumerate(part.cubes):
            key = _uuid(name, part.name, index)
            label = part.name if len(part.cubes) == 1 else f"{part.name}_{index}"
            elements.append(_cube(label, cube, pivot, key))
            children.append(key)
        groups[part.name] = {
            "name": (names or {}).get(part.name, part.name),
            "uuid": _uuid(name, part.name),
            "origin": pivot,
            "rotation": list(part.rotation),
            "export": True,
            "isOpen": True,
            "visibility": True,
            "children": children,
        }
    outliner: list[dict[str, Any]] = []
    for part in model.parts:
        home = outliner if part.parent is None else groups[part.parent]["children"]
        home.append(groups[part.name])
    source = _data_url(texture_png)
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
