"""What each kind of texture needs in a mod: models, definitions and names.

The formats are the ones of Minecraft Java 26.4.1's own files.
"""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from texture_gen.domain.export import MCMETA_SUFFIX
from texture_gen.domain.hand import HandPose, HeldModel, ItemDisplay
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.target import GameRules
from texture_gen.errors import ExportError
from texture_gen.infra.exporter.files import PlannedFile, json_bytes, read_json

_SHELF = "on_shelf"
FLAT_PLACES = ["gui", "ground", "fixed", _SHELF]
"""Where the game shows the flat icon of an item that is 3D in the hand, like the spyglass."""
_EMISSIVE = "_emissive"
_SEPARATE = "separate_transforms"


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
    def rules(self) -> GameRules:
        """How the files are in the Minecraft version of the mod."""
        return self.spec.rules

    @property
    def defines_items(self) -> bool:
        """Whether items need ``items/<name>.json``."""
        asked = self.export.item_definitions
        return self.rules.item_definitions if asked is None else asked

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


def item_definition(model: str) -> dict[str, Any]:
    """An item that always shows the same model (``items/<name>.json``)."""
    return {"model": {"type": "minecraft:model", "model": model}}


def _by_place(flat: str, solid: str, *, shelf: bool = True) -> dict[str, Any]:
    places = [place for place in FLAT_PLACES if shelf or place != _SHELF]
    case = {"when": places, "model": {"type": "minecraft:model", "model": flat}}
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
        file = self.file(model, "models", "item", name)
        # The 3D model of the hand was exported first, and this drawing is already in it.
        if not self.defines_items and _shows_flat(read_json(file.path), model):
            return []
        return [file]

    def definitions(self) -> list[PlannedFile]:
        """Shows the flat model, or keeps the one that also has a 3D model for the hand."""
        self.notes.append(f"register the item '{self.export.modid}:{self.spec.name}' in the code")
        if not self.defines_items:
            return []
        name = self.spec.name
        file = self.file(item_definition(self.id(name)), "items", name)
        existing = read_json(file.path)
        try:
            solid = existing["model"]["fallback"]["model"]
        except KeyError, TypeError:
            return [file]
        both = _by_place(self.id(name), solid, shelf=self.rules.shelf)
        return [] if existing == both else [file]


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
            plain = self.file(item_definition(self.id(name)), "items", name)
            return [plain] if self.defines_items else []
        if not (self.assets / "models" / "item" / f"{icon}.json").is_file():
            self.notes.append(f"export the flat texture '{icon}' too: the inventory shows it")
        if not self.defines_items:
            return self._by_loader(icon)
        plain_icon = item_definition(self.id(icon))
        both = _by_place(self.id(icon), self.id(name), shelf=self.rules.shelf)
        return [self.file(both, "items", icon, replaces=plain_icon)]

    def _by_loader(self, icon: str) -> list[PlannedFile]:
        """The same before Minecraft 1.21.4, with the model loader of Forge."""
        if self.spec.loader in (None, "fabric"):
            self.notes.append(
                "before Minecraft 1.21.4 the game cannot show one model in the hand and another in "
                "the inventory: code does it, or Forge (set target.loader='forge')"
            )
            return []
        path = self.assets / "models" / "item" / f"{icon}.json"
        drawing = {"parent": "minecraft:item/generated", "textures": {"layer0": self.id(icon)}}
        found = read_json(path)
        mine = isinstance(found, dict) and found.get("textures") == drawing["textures"]
        flat = found if mine else drawing
        old = self.rules.old_forge or self.spec.loader == "forge"
        both = _separate(flat, self.id(self.spec.name), "forge" if old else "neoforge")
        return [self.file(both, "models", "item", icon, replaces=found if mine else None)]


def _separate(flat: dict[str, Any], solid: str, space: str) -> dict[str, Any]:
    """A model that is flat in the inventory, on the ground and in frames, and 3D elsewhere."""
    return {
        "loader": f"{space}:{_SEPARATE}",
        "gui_light": "front",
        "base": {"parent": solid},
        "perspectives": {place: flat for place in FLAT_PLACES if place != _SHELF},
    }


def _shows_flat(found: Any, flat: dict[str, Any]) -> bool:
    """Whether a model file is one of :func:`_separate` with this drawing."""
    if not isinstance(found, dict) or not str(found.get("loader", "")).endswith(_SEPARATE):
        return False
    return bool(found.get("perspectives", {}).get("gui") == flat)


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
