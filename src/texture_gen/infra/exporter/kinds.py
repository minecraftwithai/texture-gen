"""What each kind of texture needs in a mod: models, definitions and names.

The formats are the ones of Minecraft Java 26.4.1's own files.
"""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from texture_gen.domain.export import MCMETA_SUFFIX
from texture_gen.domain.hand import HandPose, HeldModel, ItemDisplay
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.types import Face, TextureKind
from texture_gen.errors import ExportError
from texture_gen.infra.exporter.files import PlannedFile, json_bytes, read_json

FLAT_PLACES = ["gui", "ground", "fixed", "on_shelf"]
"""Where the game shows the flat icon of an item that is 3D in the hand, like the spyglass."""
_EMISSIVE = "_emissive"


@dataclass
class KindExporter(ABC):
    """The steps of an export, in order (Template Method); each kind fills in its own.

    Attributes:
        result: The generated texture.
        spec: Its spec.
        export: Mod id and options.
        assets: The ``assets/<modid>`` folder.
        notes: What the user still has to do or know.
    """

    result: TextureResult
    spec: TextureSpec
    export: ExportSpec
    assets: Path
    notes: list[str] = field(default_factory=list)

    @property
    @abstractmethod
    def folder(self) -> str:
        """Subfolder of ``textures/`` (and of ``models/``)."""

    @abstractmethod
    def models(self) -> list[PlannedFile]:
        """Models and blockstates."""

    def definitions(self) -> list[PlannedFile]:
        """The item definitions, ``items/<name>.json``."""
        return []

    @property
    def lang_key(self) -> str | None:
        """Key of the name shown in the game."""
        return f"{self.folder}.{self.export.modid}.{self.spec.name}"

    def plan(self) -> list[PlannedFile]:
        """Every file but the names."""
        return [*self.textures(), *self.models(), *self.definitions()]

    def textures(self) -> list[PlannedFile]:
        """The PNGs, each with its animation, if any."""
        files = []
        for path in self.texture_files():
            target = self.assets / "textures" / self.folder / path.name
            files.append(PlannedFile(target, path.read_bytes()))
            meta = path.with_name(path.name + MCMETA_SUFFIX)
            target_meta = target.with_name(target.name + MCMETA_SUFFIX)
            if meta.is_file():
                files.append(PlannedFile(target_meta, meta.read_bytes()))
            elif target_meta.is_file():
                self.notes.append(
                    f"{target_meta} was left by an animated version of the texture: delete it"
                )
        return files

    def texture_files(self) -> list[Path]:
        """The textures the game loads."""
        glow = f"{self.spec.name}{_EMISSIVE}.png"
        return [path for path in self.result.texture_paths if path.name != glow]

    def id(self, name: str) -> str:
        """``<modid>:<folder>/<name>``."""
        return f"{self.export.modid}:{self.folder}/{name}"

    def file(self, data: Any, *parts: str, replaces: Any = None) -> PlannedFile:
        """A JSON inside the mod's assets."""
        path = self.assets.joinpath(*parts[:-1], f"{parts[-1]}.json")
        return PlannedFile(path, json_bytes(data), replaces=replaces)


def _definition(model: str) -> dict[str, Any]:
    return {"model": {"type": "minecraft:model", "model": model}}


def _by_place(flat: str, solid: str) -> dict[str, Any]:
    case = {"when": FLAT_PLACES, "model": {"type": "minecraft:model", "model": flat}}
    return {
        "model": {
            "type": "minecraft:select",
            "property": "minecraft:display_context",
            "cases": [case],
            "fallback": {"type": "minecraft:model", "model": solid},
        }
    }


def _display(pose: HandPose) -> dict[str, Any]:
    """Both hands: the parent has its own left hand, which would keep the old pose."""

    def entry(display: ItemDisplay, side: int) -> dict[str, Any]:
        x, y, z = display.rotation
        return {
            "rotation": [x, y * side + 0.0, z * side + 0.0],
            "translation": list(display.translation),
            "scale": [display.scale] * 3,
        }

    out = {}
    for view, display in (("thirdperson", pose.thirdperson), ("firstperson", pose.firstperson)):
        if display is not None:
            out[f"{view}_righthand"] = entry(display, 1)
            out[f"{view}_lefthand"] = entry(display, -1)
    return out


class ItemExporter(KindExporter):
    """An item: a flat drawing."""

    folder = "item"

    def models(self) -> list[PlannedFile]:
        """The flat model, with the pose of ``in_hand``."""
        pose = self.spec.in_hand
        parent = pose.parent if isinstance(pose, HandPose) else pose or "generated"
        name = self.spec.name
        model: dict[str, Any] = {
            "parent": f"minecraft:item/{parent}",
            "textures": {"layer0": self.id(name)},
        }
        if isinstance(pose, HandPose) and (display := _display(pose)):
            model["display"] = display
        return [self.file(model, "models", "item", name)]

    def definitions(self) -> list[PlannedFile]:
        """Shows the flat model, or keeps the one that also has a 3D model for the hand."""
        self.notes.append(f"register the item '{self.export.modid}:{self.spec.name}' in the code")
        if not self.export.item_definitions:
            return []
        name = self.spec.name
        file = self.file(_definition(self.id(name)), "items", name)
        existing = read_json(file.path)
        try:
            solid = existing["model"]["fallback"]["model"]
        except KeyError, TypeError:
            return [file]
        return [] if existing == _by_place(self.id(name), solid) else [file]


class HeldItemExporter(KindExporter):
    """An item that is a 3D model in the hand (SPEC-031)."""

    folder = "item"

    @property
    def icon(self) -> str | None:
        """The flat texture of the inventory."""
        return self.spec.in_hand.icon if isinstance(self.spec.in_hand, HeldModel) else None

    @property
    def lang_key(self) -> str | None:
        """With an icon, the item is the icon's."""
        return super().lang_key if self.icon is None else None

    def models(self) -> list[PlannedFile]:
        """The boxes, with the texture in this mod."""
        path = self.result.item_model_path
        if path is None or not path.is_file():
            msg = f"the 3D model of {self.spec.name!r} is missing: generate the texture again"
            raise ExportError(msg)
        model = json.loads(path.read_text(encoding="utf-8"))
        model["textures"]["texture"] = self.id(self.spec.name)
        return [self.file(model, "models", "item", self.spec.name)]

    def definitions(self) -> list[PlannedFile]:
        """The icon where items are flat and the model in the hand."""
        name, icon = self.spec.name, self.icon
        if icon is None:
            self.notes.append(f"register the item '{self.export.modid}:{name}' in the code")
            plain = self.file(_definition(self.id(name)), "items", name)
            return [plain] if self.export.item_definitions else []
        if not (self.assets / "models" / "item" / f"{icon}.json").is_file():
            self.notes.append(f"export the flat texture '{icon}' too: the inventory shows it")
        if not self.export.item_definitions:
            self.notes.append(
                "before Minecraft 1.21.4 only code can show one model in the hand and another in "
                "the inventory"
            )
            return []
        plain_icon = _definition(self.id(icon))
        both = _by_place(self.id(icon), self.id(name))
        return [self.file(both, "items", icon, replaces=plain_icon)]


_FACINGS = {"north": 0, "east": 90, "south": 180, "west": 270}


class BlockExporter(KindExporter):
    """A block and its item."""

    folder = "block"

    def models(self) -> list[PlannedFile]:
        """The block model and the blockstate that chooses and turns it."""
        name, state = self.spec.name, self._state()
        model = self._model()
        files = [self.file(model, "models", "block", name)]
        if state == "axis":
            lying = {**model, "parent": "minecraft:block/cube_column_horizontal"}
            files.append(self.file(lying, "models", "block", f"{name}_horizontal"))
        files.append(self.file(self._blockstate(state), "blockstates", name))
        self._explain(state)
        return files

    def definitions(self) -> list[PlannedFile]:
        """The block as an item."""
        name = self.spec.name
        if self.export.item_definitions:
            return [self.file(_definition(self.id(name)), "items", name)]
        return [self.file({"parent": self.id(name)}, "models", "item", name)]

    @property
    def _faces(self) -> set[Face]:
        names = {path.stem.removeprefix(self.spec.name) for path in self.texture_files()}
        return {face for face in Face if (f"_{face}" if face is not Face.ALL else "") in names}

    def _texture(self, *faces: Face) -> str:
        """The first of the faces that was drawn, or the drawing of all of them."""
        face = next((face for face in faces if face in self._faces), Face.ALL)
        return self.id(self.spec.name if face is Face.ALL else f"{self.spec.name}_{face}")

    def _state(self) -> str:
        turned = bool(self._faces & {Face.FRONT, Face.BACK})
        column = self._faces == {Face.TOP, Face.SIDE}
        state = self.export.block_state
        if state == "auto":
            return "facing" if turned else "simple"
        if state == "facing" and not turned:
            msg = "block_state='facing' needs a block with a 'front' (or 'back') face"
            raise ExportError(msg)
        if state == "axis" and not column:
            msg = "block_state='axis' (a log) needs a block with only 'top' and 'side' faces"
            raise ExportError(msg)
        return state

    def _model(self) -> dict[str, Any]:
        faces = self._faces
        side = self._texture(Face.SIDE)
        front = self._texture(Face.FRONT, Face.SIDE)
        top = self._texture(Face.TOP)
        bottom = self._texture(Face.BOTTOM, *(() if Face.ALL in faces else (Face.TOP,)))
        if faces == {Face.ALL}:
            parent, textures = "cube_all", {"all": top}
        elif Face.BACK in faces:
            sides = {"north": front, "south": self._texture(Face.BACK), "east": side, "west": side}
            parent, textures = "cube", {"particle": side, "up": top, "down": bottom, **sides}
        elif Face.FRONT in faces:
            parent, textures = "orientable", {"top": top, "front": front, "side": side}
            if bottom != top:
                parent = "orientable_with_bottom"
                textures["bottom"] = bottom
        elif bottom == top:
            parent, textures = "cube_column", {"end": top, "side": side}
        else:
            parent, textures = "cube_bottom_top", {"top": top, "bottom": bottom, "side": side}
        return {"parent": f"minecraft:block/{parent}", "textures": textures}

    def _blockstate(self, state: str) -> dict[str, Any]:
        model = self.id(self.spec.name)
        variants: dict[str, Any] = {"": {"model": model}}
        if state == "facing":
            variants = {
                f"facing={side}": {"model": model} | ({"y": turn} if turn else {})
                for side, turn in sorted(_FACINGS.items())
            }
        elif state == "axis":
            lying = {"model": f"{model}_horizontal", "x": 90}
            variants = {
                "axis=x": {**lying, "y": 90},
                "axis=y": {"model": model},
                "axis=z": lying,
            }
        return {"variants": variants}

    def _explain(self, state: str) -> None:
        block = f"'{self.export.modid}:{self.spec.name}'"
        self.notes.append(f"register the block {block} and its item in the code")
        if state == "facing":
            self.notes.append("the block turns: its code needs the horizontal 'facing' property")
        elif state == "axis":
            self.notes.append("the block lies on its side: its code extends RotatedPillarBlock")
        elif self._faces == {Face.TOP, Face.SIDE}:
            self.notes.append("if it is a log or a pillar, export it with block_state='axis'")
        if any(_is_see_through(path) for path in self.texture_files()):
            self.notes.append(
                "the block has see-through pixels: use noOcclusion() in its code, or the game "
                "hides what is behind it; older versions also need its render type (cutout, or "
                "translucent for glass)"
            )


def _is_see_through(path: Path) -> bool:
    with Image.open(path) as img:
        return bool((np.asarray(img.convert("RGBA"))[..., 3] < 255).any())  # noqa: PLR2004


class EntityExporter(KindExporter):
    """A mob: the game only takes its textures from the assets."""

    folder = "entity"

    def models(self) -> list[PlannedFile]:
        """None: the model of a mob is code."""
        modid, name = self.export.modid, self.spec.name
        self.notes.append(
            f"the renderer of the mob loads '{modid}:textures/entity/{name}.png' from the code"
        )
        if self.result.model_path is not None:
            self.notes.append(
                f"its 3D model is Java code: open {self.result.model_path} in Blockbench and use "
                "File > Export"
            )
        return []

    def texture_files(self) -> list[Path]:
        """With the glowing layer, if any."""
        return list(self.result.texture_paths)


def kind_exporter(
    result: TextureResult, spec: TextureSpec, export: ExportSpec, assets: Path
) -> KindExporter:
    """The exporter for what the spec makes."""
    if spec.kind is TextureKind.BLOCK:
        return BlockExporter(result, spec, export, assets)
    if spec.kind is TextureKind.ENTITY:
        return EntityExporter(result, spec, export, assets)
    solid = spec.compose is not None and spec.compose.model is not None
    return (HeldItemExporter if solid else ItemExporter)(result, spec, export, assets)
