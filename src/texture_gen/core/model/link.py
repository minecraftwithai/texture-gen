"""Linked, repeated and mirrored parts (SPEC-033).

:func:`expand_parts` writes the copies one by one, so the rest of the tool only sees plain parts
that may have a ``parent``. As in Blockbench, joints and boxes are written with the model straight;
:func:`posed` puts every part where the turns of the ones above leave it.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

from texture_gen.core.model.geometry import Floats, euler_matrix, matrix_euler, tidy
from texture_gen.domain.model import CubeSpec, ModelSpec, PartSpec, Repeat, Vec3
from texture_gen.errors import SpecError


@dataclass(frozen=True)
class _Hold:
    """Where a part can be held: the name of a part and a point, with the model straight."""

    name: str
    point: Vec3


@dataclass
class _Made:
    """The plain parts one written part becomes, and where others are held by it."""

    parts: list[PartSpec] = field(default_factory=list)
    holds: list[_Hold] = field(default_factory=list)


def _add(a: Vec3, b: Vec3) -> Vec3:
    return tidy(np.array(a) + np.array(b))


def _flipped(point: Vec3) -> Vec3:
    return -point[0] + 0.0, point[1], point[2]


def _scaled(length: float, scale: float) -> float:
    """A length times ``scale``; whole ones stay whole, and only 0 becomes 0."""
    if length == 0 or scale == 1:
        return length
    size = abs(length) * scale
    if float(length).is_integer():
        size = max(1, math.floor(size + 0.5))
    return math.copysign(size, length)


def _scaled_cube(cube: CubeSpec, joint: Vec3, scale: float) -> CubeSpec:
    """A box measured from its joint, resized around it and put at ``joint``.

    The corner follows the rounded side, so boxes that touch still touch.
    """
    sides = [_scaled(side, scale) for side in cube.size]
    corner = [
        at * (new / old if old else scale)
        for at, new, old in zip(cube.origin, sides, cube.size, strict=True)
    ]
    size = tuple(int(side) if float(side).is_integer() else side for side in sides)
    origin = tidy(np.array(corner) + np.array(joint))
    return cube.model_copy(update={"origin": origin, "size": size})


def _loose(cube: CubeSpec) -> CubeSpec:
    return cube.model_copy(update={"uv": None}) if cube.faces is None else cube


def _copies(part: PartSpec, repeat: Repeat, joint: Vec3, parent: str | None) -> _Made:
    """The copies of ``part``, whose boxes are measured from its joint."""
    made = _Made()
    own, grow = euler_matrix(part.rotation), (repeat.end_scale - 1) / (repeat.count - 1)
    first = f"{part.name}_1"
    for index in range(repeat.count):
        scale = 1 + grow * index
        name = f"{part.name}_{index + 1}"
        if index == 0:
            rotation = part.rotation
        elif repeat.linked:
            rotation = repeat.rotation
        else:
            x, y, z = (angle * index for angle in repeat.rotation)
            rotation = matrix_euler(euler_matrix((x, y, z)) @ own)
        cubes = tuple(_scaled_cube(cube, joint, scale) for cube in part.cubes)
        made.parts.append(
            part.model_copy(
                update={
                    "name": name,
                    "parent": parent,
                    "pivot": joint,
                    "rotation": rotation,
                    "cubes": cubes if index == 0 else tuple(_loose(cube) for cube in cubes),
                    "texture_from": first if index and repeat.same_texture else part.texture_from,
                }
            )
        )
        if not repeat.linked:
            made.holds.append(_Hold(name, joint))
        step = [_scaled(side, scale if repeat.linked else 1.0) for side in repeat.step]
        joint = _add(joint, (step[0], step[1], step[2]))
        parent = name if repeat.linked else parent
    if repeat.linked:
        made.holds.append(_Hold(made.parts[-1].name, joint))
    return made


class _Expander:
    """Writes the copies of every part, the ones above first."""

    def __init__(self, model: ModelSpec) -> None:
        self.written = {part.name: part for part in model.parts}
        self.mirrors = {p.mirror_as: p.name for p in model.parts if p.mirror_as is not None}
        self.made: dict[str, _Made] = {}
        self.twins: dict[str, str] = {}
        self.open: list[str] = []

    def make(self, name: str) -> _Made:
        """What the written part ``name`` becomes; its mirrored copy goes under its own name."""
        if name in self.made:
            return self.made[name]
        if name in self.open:
            circle = " -> ".join([*self.open[self.open.index(name) :], name])
            msg = f"the parts hold each other in a circle ({circle}): take one 'parent' out"
            raise SpecError(msg)
        self.open.append(name)
        part = self.written[name]
        made = self._place(part)
        self.open.pop()
        self.made[name] = made
        if part.mirror_as is not None:
            self.made[part.mirror_as] = self._mirror(part, part.mirror_as, made)
        return made

    def _holds(self, part: PartSpec, name: str) -> list[_Hold]:
        """Where ``part`` is held when its parent is called ``name``."""
        owner = self.mirrors.get(name, name)
        if owner in self.written:
            self.make(owner)
            return self.made[name].holds
        for group in (*self.written, *self.mirrors):
            owner = self.mirrors.get(group, group)
            if name.startswith(f"{group}_") and self.written[owner].repeat is not None:
                self.make(owner)
                for copy in self.made[group].parts:
                    if copy.name == name:
                        return [_Hold(name, copy.pivot)]
        msg = (
            f"part {part.name!r} is held by {name!r}, but there is no part {name!r}: use one of "
            f"{', '.join((*self.written, *self.mirrors))}"
        )
        raise SpecError(msg)

    def _place(self, part: PartSpec) -> _Made:
        plain = {"at": None, "repeat": None, "mirror_as": None}
        if part.parent is None:
            return self._repeat(part.model_copy(update=plain), part.repeat, part.pivot, None)
        holds = self._holds(part, part.parent)
        if len(holds) > 1 and part.at is None:
            msg = (
                f"part {part.name!r} is held by every copy of {part.parent!r}: say where with "
                f"'at', from the joint of each copy, or name one, like '{holds[0].name}'"
            )
            raise SpecError(msg)
        made = _Made()
        for index, hold in enumerate(holds, start=1):
            many = len(holds) > 1
            name = f"{part.name}_{index}" if many else part.name
            own = part.model_copy(update={**plain, "name": name})
            joint = part.pivot if part.at is None else _add(hold.point, part.at)
            one = self._repeat(own, part.repeat, joint, hold.name, local=part.at is not None)
            if many or part.repeat is not None:
                one.parts = [p.model_copy(update={"copy_of": part.name}) for p in one.parts]
            if index > 1 and self._texture(hold.name) == self._texture(holds[0].name):
                one.parts = [
                    p.model_copy(update={"texture_from": first.texture_from or first.name})
                    for p, first in zip(one.parts, made.parts, strict=False)
                ]
            made.parts += one.parts
            made.holds += one.holds
        return made

    def _texture(self, name: str) -> str:
        """The part whose texture the finished part ``name`` shows."""
        (part,) = [p for made in self.made.values() for p in made.parts if p.name == name]
        return part.texture_from or name

    def _repeat(
        self,
        part: PartSpec,
        repeat: Repeat | None,
        joint: Vec3,
        parent: str | None,
        *,
        local: bool = False,
    ) -> _Made:
        if not local and repeat is None:
            held = part.model_copy(update={"parent": parent})
            return _Made([held], [_Hold(part.name, part.pivot)])
        if not local:  # measured from the joint, like the rest
            back = tidy(-np.array(joint))
            cubes = tuple(_scaled_cube(cube, back, 1.0) for cube in part.cubes)
            part = part.model_copy(update={"cubes": cubes})
        if repeat is not None:
            made = _copies(part, repeat, joint, parent)
            made.parts = [p.model_copy(update={"copy_of": part.name}) for p in made.parts]
            return made
        cubes = tuple(_scaled_cube(cube, joint, 1.0) for cube in part.cubes)
        update = {"cubes": cubes, "pivot": joint, "parent": parent}
        return _Made([part.model_copy(update=update)], [_Hold(part.name, joint)])

    def _mirror(self, part: PartSpec, name: str, made: _Made) -> _Made:
        if any(cube.faces is not None for cube in part.cubes):
            msg = f"part {part.name!r} has boxes with their own 'faces': they cannot be mirrored"
            raise SpecError(msg)
        names = {p.name: name + p.name.removeprefix(part.name) for p in made.parts}
        self.twins |= names
        out = _Made(holds=[_Hold(names[hold.name], _flipped(hold.point)) for hold in made.holds])
        for one in made.parts:
            x, y, z = one.rotation
            cubes = tuple(
                cube.model_copy(
                    update={
                        "origin": _flipped((cube.origin[0] + cube.size[0], *cube.origin[1:])),
                        "mirror": not cube.mirror,
                    }
                )
                for cube in one.cubes
            )
            update = {
                "name": names[one.name],
                "parent": None if one.parent is None else self.twins.get(one.parent, one.parent),
                "pivot": _flipped(one.pivot),
                "rotation": (x, -y + 0.0, -z + 0.0),
                "cubes": cubes,
                "texture_from": one.name,
                "copy_of": None if one.copy_of is None else name,
            }
            out.parts.append(one.model_copy(update=update))
        return out


def _repeated(names: Iterable[str]) -> list[str]:
    names = list(names)
    return sorted({name for name in names if names.count(name) > 1})


def expand_parts(model: ModelSpec) -> ModelSpec:
    """Write every copy as a part of its own; the only links left are ``parent``.

    A part called ``tail`` with ``repeat`` becomes ``tail_1``, ``tail_2``..., with ``copy_of`` set
    to ``tail``. Doing it again changes nothing.

    Raises:
        SpecError: A parent that does not exist, parts that hold each other in a circle, a name
            taken twice, or a part that cannot be mirrored or show the texture asked for.
    """
    expander = _Expander(model)
    taken = _repeated([*expander.written, *(p.mirror_as for p in model.parts if p.mirror_as)])
    parts: list[PartSpec] = []
    if not taken:
        for part in model.parts:
            parts += expander.make(part.name).parts
            if part.mirror_as is not None:
                parts += expander.made[part.mirror_as].parts
        taken = _repeated(part.name for part in parts)
    if taken:
        msg = (
            f"the name {taken[0]!r} is taken twice, by a part and by a copy ('repeat' writes "
            "<name>_1, <name>_2...; 'mirror_as' is a new name): change one of them"
        )
        raise SpecError(msg)
    out = model.model_copy(update={"parts": tuple(parts)})
    names = {part.name for part in parts}
    return out.model_copy(
        update={"parts": tuple(_with_owner(part, out, names) for part in out.parts)}
    )


def _with_owner(part: PartSpec, model: ModelSpec, names: set[str]) -> PartSpec:
    """``part`` with ``texture_from`` naming one plain part: copy by copy, for repeated ones."""
    wanted = part.texture_from
    if wanted is None or wanted in names:
        return part
    copies = [p.name for p in model.parts if p.copy_of == wanted]
    if not copies:
        msg = f"part {part.name!r} shows the texture of {wanted!r}, but there is no part {wanted!r}"
        raise SpecError(msg)
    mine = [p.name for p in model.parts if p.copy_of == part.copy_of] if part.copy_of else []
    index = mine.index(part.name) if mine else 0
    return part.model_copy(update={"texture_from": copies[index % len(copies)]})


def texture_owners(model: ModelSpec) -> dict[int, int]:
    """Which part's texture each part with ``texture_from`` shows, by index.

    Raises:
        SpecError: The part does not exist, its boxes have other sizes, or they go in a circle.
    """
    index = {part.name: i for i, part in enumerate(model.parts)}
    owners: dict[int, int] = {}
    for i, part in enumerate(model.parts):
        owner = part
        seen = {part.name}
        while owner.texture_from is not None:
            if owner.texture_from not in index:
                wanted = owner.texture_from
                msg = f"part {owner.name!r} shows the texture of {wanted!r}: no part {wanted!r}"
                raise SpecError(msg)
            owner = model.parts[index[owner.texture_from]]
            if owner.name in seen:
                msg = f"the 'texture_from' of {part.name!r} goes in a circle: take one out"
                raise SpecError(msg)
            seen.add(owner.name)
        if owner is part:
            continue
        if [cube.uv_size for cube in part.cubes] != [cube.uv_size for cube in owner.cubes]:
            msg = (
                f"part {part.name!r} shows the texture of {owner.name!r}: both need the same "
                "number of boxes, with the same sizes"
            )
            raise SpecError(msg)
        owners[i] = index[owner.name]
    return owners


def posed(model: ModelSpec) -> ModelSpec:
    """The same model without links: every part turned and moved to where it ends up."""
    if all(part.parent is None for part in model.parts):
        return model
    written = {part.name: part for part in model.parts}
    done: dict[str, tuple[Floats, Floats]] = {}

    def frame(name: str) -> tuple[Floats, Floats]:
        """The whole turn of a part and where its joint ends up."""
        if name not in done:
            part = written[name]
            turn, joint = euler_matrix(part.rotation), np.array(part.pivot, dtype=np.float64)
            if part.parent is not None:
                above, at = frame(part.parent)
                joint = at + above @ (joint - np.array(written[part.parent].pivot))
                turn = above @ turn
            done[name] = turn, joint
        return done[name]

    parts = []
    for part in model.parts:
        if part.parent is None:
            parts.append(part)
            continue
        turn, joint = frame(part.name)
        shift = joint - np.array(part.pivot)
        cubes = tuple(
            cube.model_copy(update={"origin": tidy(np.array(cube.origin) + shift)})
            for cube in part.cubes
        )
        update = {
            "parent": None,
            "pivot": tidy(joint),
            "rotation": matrix_euler(turn),
            "cubes": cubes,
        }
        parts.append(part.model_copy(update=update))
    return model.model_copy(update={"parts": tuple(parts)})
