"""Read a Blockbench project into a model this tool can paint (SPEC-030).

Groups inside groups are flattened: every group with boxes becomes one part, with the turns of
the groups around it added to its own, so the model stands exactly as in Blockbench.
"""

import base64
import binascii
import io
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from texture_gen.core.model.bbmodel import BB_FACES
from texture_gen.core.model.geometry import DECIMALS, euler_matrix, matrix_euler, tidy
from texture_gen.core.model.uv import part_mask
from texture_gen.domain.model import CubeFace, CubeSpec, FaceUV, ModelSpec, PartSpec, Vec3
from texture_gen.domain.sizes import MAX_SIZE
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

type Json = dict[str, Any]
type Floats = NDArray[np.float64]

OLDEST_FORMAT = (3, 2)
"""Older projects turn their groups the other way around the z axis."""
OLD_MIRROR = (4, 5)
"""Before this one, box UV projects wrote a mirrored box as ``shade: false``."""
_FLOAT_BOX_UV = "modded_entity"
"""The format whose box layout uses sizes with fractions; the others round down."""
_LISTED = 6


@dataclass(frozen=True, eq=False)
class ImportedModel:
    """A project as read.

    Attributes:
        model: The parts and the atlas size.
        atlas: The texture, or ``None`` when the project has none.
        texture_index: Which of the project's textures it is.
        animations: Names of the animations in the file.
        notes: What was changed or left out, for the user.
    """

    model: ModelSpec
    atlas: RGBAImage | None
    texture_index: int
    animations: tuple[str, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True, eq=False)
class _Turn:
    """Where a group puts what is inside it: ``turn · point + move``."""

    turn: Floats = field(default_factory=lambda: np.eye(3))
    move: Floats = field(default_factory=lambda: np.zeros(3))

    def inside(self, origin: Vec3, rotation: Vec3) -> _Turn:
        """The turn of something with its own pivot and rotation inside this one."""
        own, pivot = euler_matrix(rotation), np.array(origin)
        return _Turn(self.turn @ own, self.turn @ (pivot - own @ pivot) + self.move)

    def place(self, point: Vec3) -> Floats:
        """Where a point ends up."""
        return np.asarray(self.turn @ np.array(point) + self.move)


def _vec(data: Mapping[str, Any], key: str, default: float = 0.0) -> Vec3:
    raw = data.get(key) or (default,) * 3
    try:
        x, y, z = (float(value) + 0.0 for value in raw)
    except (TypeError, ValueError) as exc:
        msg = f"{data.get('name', 'an element')!r} has an invalid {key!r}: {raw!r}"
        raise SpecError(msg) from exc
    return x, y, z


def _format(data: object) -> tuple[int, int]:
    meta = data.get("meta") if isinstance(data, dict) else None
    found = re.match(r"(\d+)(?:\.(\d+))?", str((meta or {}).get("format_version", "")))
    if found is None:
        msg = "this is not a Blockbench project (.bbmodel): 'meta.format_version' is missing"
        raise SpecError(msg)
    version = int(found[1]), int(found[2] or 0)
    if version < OLDEST_FORMAT:
        msg = f"the project uses the old format {found[0]}: open it in Blockbench and save it again"
        raise SpecError(msg)
    return version


# ---------------------------------------------------------------------- textures


def _texture_index(face: Mapping[str, Any]) -> int | None:
    """Index of the texture of a face; ``None`` when it is not drawn."""
    index = face.get("texture", 0)
    if index is None or index is False or not face.get("enabled", True):
        return None
    return int(index) if str(index).isdigit() else 0


def _pick_texture(data: Json, elements: list[Json], wanted: str | None) -> int:
    names = [str(texture.get("name", "")) for texture in data.get("textures") or []]
    if wanted is not None:
        for index, name in enumerate(names):
            if wanted in (name, name.removesuffix(".png")):
                return index
        listed = ", ".join(names) or "none"
        msg = f"the project has no texture {wanted!r}: it has {listed}"
        raise SpecError(msg)
    used = Counter(
        _texture_index(face) for item in elements for face in (item.get("faces") or {}).values()
    )
    counts = [(used[index], -index) for index in range(len(names))]
    return -max(counts)[1] if counts else 0


def _image(texture: Mapping[str, Any]) -> RGBAImage | None:
    head, _, payload = str(texture.get("source") or "").partition(",")
    if not head.startswith("data:image") or not payload:
        return None
    try:
        with Image.open(io.BytesIO(base64.b64decode(payload))) as opened:
            image: RGBAImage = np.array(opened.convert("RGBA"), dtype=np.uint8)
    except (binascii.Error, OSError, ValueError) as exc:
        msg = f"the texture inside the project cannot be read: {exc}"
        raise SpecError(msg) from exc
    if max(image.shape[:2]) > MAX_SIZE:
        msg = f"the texture is {image.shape[1]}x{image.shape[0]}: the largest side is {MAX_SIZE}"
        raise SpecError(msg)
    return image


@dataclass(frozen=True)
class _Atlas:
    """How the UVs of the project fall on the texture."""

    index: int
    any_texture: bool
    texel: tuple[float, float]
    width: int
    height: int
    float_box: bool


# ---------------------------------------------------------------------- boxes


def _is_box(element: Json, atlas: _Atlas, size: Vec3) -> bool:
    """Whether the box is exactly Minecraft's layout: whole sizes and place, every face shown."""
    faces = element.get("faces") or {}
    offset = element.get("uv_offset") or (0, 0)
    whole = all(float(value).is_integer() for value in (*size, *offset))
    shown = all(
        not atlas.any_texture or _texture_index(faces.get(name) or {}) == atlas.index
        for name in BB_FACES.values()
    )
    plain = _vec(element, "stretch", 1.0) == (1.0, 1.0, 1.0)
    positive = float(element.get("inflate") or 0) >= 0 and min(offset) >= 0
    return whole and shown and plain and positive and atlas.texel == (1.0, 1.0)


def _box_faces(element: Json, atlas: _Atlas, size: Vec3) -> dict[CubeFace, FaceUV]:
    """The box layout written face by face, for boxes :class:`CubeSpec` cannot lay out."""
    w, h, d = size if atlas.float_box else tuple(math.floor(side + 1e-7) for side in size)
    u, v = (float(value) for value in (element.get("uv_offset") or (0, 0)))
    corners = {
        CubeFace.RIGHT: (0, d, d, d + h),
        CubeFace.LEFT: (d + w, d, 2 * d + w, d + h),
        CubeFace.TOP: (d + w, d, d, 0),
        CubeFace.BOTTOM: (d + 2 * w, 0, d + w, d),
        CubeFace.BACK: (2 * d + w, d, 2 * d + 2 * w, d + h),
        CubeFace.FRONT: (d, d, d + w, d + h),
    }
    if element.get("mirror_uv"):
        corners = {face: (u1, v0, u0, v1) for face, (u0, v0, u1, v1) in corners.items()}
        right, left = CubeFace.RIGHT, CubeFace.LEFT
        corners[right], corners[left] = corners[left], corners[right]
    return {
        face: FaceUV(uv=(u + u0, v + v0, u + u1, v + v1))
        for face, (u0, v0, u1, v1) in corners.items()
    }


def _own_faces(element: Json) -> dict[CubeFace, FaceUV]:
    out = {}
    for face, name in BB_FACES.items():
        data = (element.get("faces") or {}).get(name) or {}
        if "uv" not in data:
            continue
        u0, v0, u1, v1 = (float(value) for value in data["uv"])
        turn = cast(Literal[0, 90, 180, 270], int(data.get("rotation") or 0) % 360 // 90 * 90)
        out[face] = FaceUV(uv=(u0, v0, u1, v1), rotation=turn)
    return out


def _on_texture(
    faces: dict[CubeFace, FaceUV], element: Json, atlas: _Atlas
) -> dict[CubeFace, FaceUV]:
    """The faces that show the chosen texture, in its pixels and inside it."""
    out = {}
    for face, own in faces.items():
        data = (element.get("faces") or {}).get(BB_FACES[face]) or {}
        if atlas.any_texture and _texture_index(data) != atlas.index:
            continue
        limits = (atlas.width, atlas.height) * 2
        u0, v0, u1, v1 = (
            round(min(max(value * scale, 0.0), float(limit)), DECIMALS)
            for value, scale, limit in zip(own.uv, atlas.texel * 2, limits, strict=True)
        )
        if u0 != u1 and v0 != v1:
            out[face] = own.model_copy(update={"uv": (u0, v0, u1, v1)})
    return out


def _cube(element: Json, atlas: _Atlas, *, box: bool, shift: Floats) -> CubeSpec | None:
    """One box moved by ``shift``; ``None`` when no face of it shows the texture."""
    start, end = np.array(_vec(element, "from")), np.array(_vec(element, "to"))
    low, high = np.minimum(start, end), np.maximum(start, end)
    size = tidy(high - low)
    inflate = float(element.get("inflate") or 0)
    if box and _is_box(element, atlas, size):
        u, v = (int(value) for value in (element.get("uv_offset") or (0, 0)))
        return CubeSpec(
            origin=tidy(low + shift),
            size=size,
            uv=(u, v),
            mirror=bool(element.get("mirror_uv")),
            inflate=inflate,
        )
    faces = _box_faces(element, atlas, size) if box else _own_faces(element)
    faces = _on_texture(faces, element, atlas)
    if not faces:
        return None
    half = (high - low) / 2 * np.array(_vec(element, "stretch", 1.0)) + min(inflate, 0.0)
    center, half = (low + high) / 2, np.maximum(half, 0.0)
    return CubeSpec(
        origin=tidy(center - half + shift),
        size=tidy(half * 2),
        faces=faces,
        inflate=max(inflate, 0.0),
    )


# ---------------------------------------------------------------------- parts


class _Names:
    """Unique snake_case names."""

    def __init__(self) -> None:
        self._used: set[str] = set()

    def give(self, *words: object) -> str:
        text = "_".join(str(word) for word in words)
        plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
        spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", plain)
        base = re.sub(r"[^a-z0-9]+", "_", spaced.lower()).strip("_") or "part"
        base = base if base[0].isalpha() else f"part_{base}"
        name = base
        for number in range(2, len(self._used) + 3):
            if name not in self._used:
                break
            name = f"{base}_{number}"
        self._used.add(name)
        return name


def _groups(data: Json) -> Iterator[tuple[Json, _Turn, list[str]]]:
    """Every group with where it is and the elements right inside it, parents first.

    Blockbench 5 keeps the attributes in ``groups`` and only the tree in ``outliner``; older files
    (and this tool) keep them in the tree itself. The elements outside any group come first, with
    an empty group.
    """
    attributes = {group.get("uuid"): group for group in data.get("groups") or []}
    tree = data.get("outliner") or []
    yield {}, _Turn(), [node for node in tree if isinstance(node, str)]
    pending = [(node, _Turn()) for node in tree if isinstance(node, dict)]
    while pending:
        node, around = pending.pop(0)
        group = {**attributes.get(node.get("uuid"), {}), **node}
        turn = around.inside(_vec(group, "origin"), _vec(group, "rotation"))
        children = group.get("children") or []
        yield group, turn, [child for child in children if isinstance(child, str)]
        pending[:0] = [(child, turn) for child in children if isinstance(child, dict)]


def _part(name: str, turn: _Turn, pivot: Vec3, cubes: list[CubeSpec]) -> PartSpec:
    return PartSpec(
        name=name,
        pivot=tidy(turn.place(pivot)),
        rotation=matrix_euler(turn.turn),
        cubes=tuple(cubes),
    )


def _parts(data: Json, elements: dict[str, Json], atlas: _Atlas) -> list[PartSpec]:
    names, parts, named = _Names(), [], _all(data)
    project_box = bool((data.get("meta") or {}).get("box_uv"))

    def cube(element: Json, turn: _Turn, pivot: Vec3) -> CubeSpec | None:
        box = bool(element.get("box_uv", project_box))
        return _cube(element, atlas, box=box, shift=turn.place(pivot) - np.array(pivot))

    for group, turn, children in _groups(data):
        own = [elements[key] for key in children if key in elements]
        if not group:
            own += [element for key, element in elements.items() if key not in named]
        pivot = _vec(group, "origin")
        together: list[Json] = []
        alone: list[Json] = []
        for item in own:
            turned = _vec(item, "rotation") != (0.0, 0.0, 0.0)
            (alone if turned or not group else together).append(item)
        cubes = [found for item in together if (found := cube(item, turn, pivot)) is not None]
        if cubes:
            parts.append(_part(names.give(group.get("name", "part")), turn, pivot, cubes))
        for item in alone:
            at = _vec(item, "origin")
            inner = turn.inside(at, _vec(item, "rotation"))
            found = cube(item, inner, at)
            if found is not None:
                label = [group["name"]] if "name" in group else []
                parts.append(
                    _part(names.give(*label, item.get("name", "cube")), inner, at, [found])
                )
    return parts


def _all(data: Json) -> set[str]:
    """Every element named somewhere in the outliner."""
    found: set[str] = set()
    pending = list(data.get("outliner") or [])
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            pending += node.get("children") or []
        else:
            found.add(str(node))
    return found


def _see_through(part: PartSpec, atlas: RGBAImage) -> bool:
    mask = part_mask(part, *atlas.shape[:2])
    return bool((atlas[mask][:, 3] == 0).any())


def parse_bbmodel(data: object, texture: str | None = None) -> ImportedModel:
    """Read a Blockbench project.

    Args:
        data: The JSON of a ``.bbmodel``.
        texture: Name of the texture to paint; by default the one most faces show.

    Returns:
        The model and its texture.

    Raises:
        SpecError: Not a project, too old, no boxes, or no such texture.
    """
    version = _format(data)
    project = cast(Json, data)
    notes: list[str] = []
    elements: dict[str, Json] = {}
    left_out: Counter[str] = Counter()
    for index, element in enumerate(project.get("elements") or []):
        kind = str(element.get("type", "cube"))
        if kind != "cube":
            left_out[kind] += 1
        elif element.get("visibility") is False or element.get("export") is False:
            left_out["hidden box"] += 1
        else:
            if version < OLD_MIRROR and project["meta"].get("box_uv"):
                element = {**element, "mirror_uv": element.get("shade") is False}  # noqa: PLW2901
            elements[str(element.get("uuid", index))] = element
    if not elements:
        msg = "the project has no visible boxes to paint"
        raise SpecError(msg)
    if left_out:
        listed = ", ".join(f"{count} {kind}" for kind, count in sorted(left_out.items()))
        notes.append(f"not painted, but kept in the file: {listed}")

    index = _pick_texture(project, list(elements.values()), texture)
    textures = project.get("textures") or []
    image = _image(textures[index]) if textures else None
    if len(textures) > 1:
        others = [str(t.get("name")) for i, t in enumerate(textures) if i != index]
        more = "..." if len(others) > _LISTED else ""
        notes.append(
            f"painting the texture {textures[index].get('name')!r}; faces with the others are left "
            f"out: {', '.join(others[:_LISTED])}{more}"
        )
    if textures and image is None:
        notes.append("the texture is not inside the project: paint it from the start")
    resolution = project.get("resolution") or {}
    chosen = textures[index] if textures else {}
    uv_width = float(chosen.get("uv_width") or resolution.get("width") or 16)
    uv_height = float(chosen.get("uv_height") or resolution.get("height") or 16)
    height, width = (int(uv_height), int(uv_width)) if image is None else image.shape[:2]
    faces = [face for e in elements.values() for face in (e.get("faces") or {}).values()]
    atlas = _Atlas(
        index=index,
        any_texture=any(_texture_index(face) == index for face in faces) and bool(textures),
        texel=(width / uv_width, height / uv_height),
        width=width,
        height=height,
        float_box=str(project["meta"].get("model_format") or "") == _FLOAT_BOX_UV,
    )
    parts = _parts(project, elements, atlas)
    if not parts:
        msg = "no box of the project shows its texture"
        raise SpecError(msg)
    if image is not None:
        parts = [part.model_copy(update={"overlay": _see_through(part, image)}) for part in parts]
    return ImportedModel(
        model=ModelSpec(
            texture_width=width, texture_height=height, parts=tuple(parts), shared_uv=True
        ),
        atlas=image,
        texture_index=index,
        animations=tuple(str(a.get("name", "")) for a in project.get("animations") or []),
        notes=tuple(notes),
    )
