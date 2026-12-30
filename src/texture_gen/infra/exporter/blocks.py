"""Blocks in a mod: cubes, boxes and plants, with their states (SPEC-010, SPEC-037, SPEC-038)."""

import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from texture_gen.domain.block import AGE, HALF, BlockSpec, state_file
from texture_gen.domain.types import Face
from texture_gen.errors import ExportError
from texture_gen.infra.exporter.files import PlannedFile
from texture_gen.infra.exporter.kinds import KindExporter, item_definition

type Properties = dict[str, str]

_FACINGS = {"north": 0, "east": 90, "south": 180, "west": 270}
_OPAQUE = 255
_NOTHING = "minecraft:block/air"
"""A model that draws nothing: the upper half of a plant that is still small."""
_FOREIGN = "modid:"
"""Namespace of the models the tool leaves in the work dir."""
_FORGES = ("forge", "neoforge")


def _alpha(path: Path) -> Any:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))[..., 3]


def _key(properties: Properties) -> str:
    return ",".join(f"{name}={value}" for name, value in sorted(properties.items()))


class BlockExporter(KindExporter):
    """A block and its item: a cube, or boxes painted one by one."""

    folder = "block"

    @property
    def block(self) -> BlockSpec:
        """What the block has besides its drawing."""
        return self.spec.block or BlockSpec()

    # ------------------------------------------------------------------ files

    def models(self) -> list[PlannedFile]:
        """One model per look and the blockstate that chooses and turns them."""
        state = self._placement()
        looks = [None, *(s for s, look in self.block.states.items() if not look.is_main)]
        files = []
        for look in looks:
            name, model = self._name(look), self._look(look)
            files.append(self.file(model, "models", "block", name))
            if state == "axis" and "elements" not in model and self._is_cube(look):
                lying = {**model, "parent": "minecraft:block/cube_column_horizontal"}
                files.append(self.file(lying, "models", "block", f"{name}_horizontal"))
        files.append(self.file(self._blockstate(state), "blockstates", self.spec.name))
        self._explain(state)
        return files

    def definitions(self) -> list[PlannedFile]:
        """The block as an item: in 3D, or a flat texture."""
        name, icon = self.spec.name, self.block.icon
        if icon is not None:
            return self.flat_item(f"{self.export.modid}:item/{icon}")
        if self.defines_items:
            return [self.file(item_definition(self.id(name)), "items", name)]
        return [self.file({"parent": self.id(name)}, "models", "item", name)]

    def flat_item(self, texture: str) -> list[PlannedFile]:
        """An item that shows a texture, like flowers and lanterns."""
        name = self.spec.name
        model = {"parent": "minecraft:item/generated", "textures": {"layer0": texture}}
        files = [self.file(model, "models", "item", name)]
        if self.defines_items:
            own = f"{self.export.modid}:item/{name}"
            files.append(self.file(item_definition(own), "items", name))
        icon = self.block.icon
        if icon and not (self.assets / "textures" / "item" / f"{icon}.png").is_file():
            self.notes.append(f"export the item texture '{icon}' too: the inventory shows it")
        return files

    # ------------------------------------------------------------------ models

    def _name(self, state: str | None) -> str:
        return self.spec.name if state is None else f"{self.spec.name}_{state_file(state)}"

    def _is_cube(self, state: str | None) -> bool:
        return (state or "") not in self.result.block_model_paths and (
            "" not in self.result.block_model_paths
        )

    def _look(self, state: str | None) -> dict[str, Any]:
        """The model of a state (``None``: the main one)."""
        path = self.result.block_model_paths.get(state or "")
        if path is not None:
            return self._with_render(self.own_model(path))
        if not self._is_cube(state):  # the same boxes with another drawing
            texture = {"texture": self.id(self._name(state))}
            base = self.own_model(self.result.block_model_paths[""])
            render = {k: v for k, v in base.items() if k == "render_type"}
            own = {"parent": self.id(self.spec.name), **render, "textures": texture}
            return self._with_render(own)
        return self._with_render(self._model(self._name(state)))

    def own_model(self, path: Path) -> dict[str, Any]:
        """A model of the work dir, with the textures in this mod."""
        if not path.is_file():
            msg = f"the model {path.name} is missing: generate {self.spec.name!r} again"
            raise ExportError(msg)
        model: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        own = f"{self.export.modid}:"
        model["textures"] = {
            key: own + value.removeprefix(_FOREIGN) for key, value in model["textures"].items()
        }
        return model

    def render(self) -> str:
        """How the game has to draw a cube: ``solid``, ``cutout`` or ``translucent``."""
        if self.block.render != "auto":
            return self.block.render
        alphas = [_alpha(path) for path in self.texture_files()]
        if all((alpha == _OPAQUE).all() for alpha in alphas):
            return "solid"
        mixed = any(((alpha > 0) & (alpha < _OPAQUE)).any() for alpha in alphas)
        return "translucent" if mixed else "cutout"

    def _with_render(self, model: dict[str, Any]) -> dict[str, Any]:
        """``model`` with its render type, for the mod loaders that read it there."""
        asked = model.pop("render_type", None)
        if self.spec.loader not in _FORGES:
            return model
        if asked is None and (kind := self.render()) != "solid":
            asked = None if self.result.block_model_paths else f"minecraft:{kind}"
        return model if asked is None else {"render_type": asked, **model}

    @property
    def _faces(self) -> set[Face]:
        names = {path.stem.removeprefix(self.spec.name) for path in self.texture_files()}
        return {face for face in Face if (f"_{face}" if face is not Face.ALL else "") in names}

    def _texture(self, name: str, *faces: Face) -> str:
        """The first of the faces that was drawn, or the drawing of all of them.

        ``name`` is the block or one of its states; what a state did not draw is the block's.
        """
        face = next((face for face in faces if face in self._faces), Face.ALL)
        ending = "" if face is Face.ALL else f"_{face}"
        drawn = {path.stem for path in self.texture_files()}
        own = name + ending
        return self.id(own if own in drawn else self.spec.name + ending)

    def _model(self, name: str) -> dict[str, Any]:
        faces = self._faces
        side = self._texture(name, Face.SIDE)
        front = self._texture(name, Face.FRONT, Face.SIDE)
        top = self._texture(name, Face.TOP)
        bottom = self._texture(name, Face.BOTTOM, *(() if Face.ALL in faces else (Face.TOP,)))
        if faces == {Face.ALL}:
            parent, textures = "cube_all", {"all": top}
        elif Face.BACK in faces:
            back = self._texture(name, Face.BACK)
            sides = {"north": front, "south": back, "east": side, "west": side}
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

    # ------------------------------------------------------------------ blockstate

    def _placement(self) -> str:
        asked = self.block.placement
        state = self.export.block_state if asked == "auto" else asked
        turned = bool(self._faces & {Face.FRONT, Face.BACK})
        column = self._faces == {Face.TOP, Face.SIDE}
        if state == "auto":
            return "facing" if turned else "simple"
        if not self._is_cube(None):
            return state
        if state == "facing" and not turned:
            msg = "block_state='facing' needs a block with a 'front' (or 'back') face"
            raise ExportError(msg)
        if state == "axis" and not column:
            msg = "block_state='axis' (a log) needs a block with only 'top' and 'side' faces"
            raise ExportError(msg)
        return state

    def placed(self, state: str) -> list[tuple[Properties, dict[str, int], bool]]:
        """Every way to place the block: properties, turn, and whether it lies on its side."""
        if state == "facing":
            return [({"facing": s}, {"y": t} if t else {}, False) for s, t in _FACINGS.items()]
        if state == "axis":
            return [
                ({"axis": "x"}, {"x": 90, "y": 90}, True),
                ({"axis": "y"}, {}, False),
                ({"axis": "z"}, {"x": 90}, True),
            ]
        return [({}, {}, False)]

    def looks(self) -> list[tuple[Properties, str]]:
        """Every combination of the other properties, and the model it shows."""
        return [(own, self.id(self._name(state))) for own, state in self.block.combinations()]

    def _blockstate(self, state: str) -> dict[str, Any]:
        variants = {}
        for own, model in self.looks():
            for place, turn, lies in self.placed(state):
                lying = lies and self._is_cube(None)
                shown = f"{model}_horizontal" if lying else model
                variants[_key(own | place)] = {"model": shown, **turn}
        return {"variants": dict(sorted(variants.items()))}

    # ------------------------------------------------------------------ notes

    def _explain(self, state: str) -> None:
        block = f"'{self.export.modid}:{self.spec.name}'"
        self.notes.append(f"register the block {block} and its item in the code")
        if state == "facing":
            self.notes.append("the block turns: its code needs the horizontal 'facing' property")
        elif state == "axis":
            self.notes.append("the block lies on its side: its code extends RotatedPillarBlock")
        elif self._faces == {Face.TOP, Face.SIDE}:
            self.notes.append("if it is a log or a pillar, export it with block_state='axis'")
        for name, values in self.block.properties().items():
            self.notes.append(f"its code needs the property '{name}': {', '.join(values)}")
        self._explain_shape()
        self.explain_render()

    def explain_render(self) -> None:
        """What the code has to do about empty and see-through pixels."""
        path = self.result.block_model_paths.get("")
        if path is not None:
            asked = json.loads(path.read_text(encoding="utf-8")).get("render_type", "solid")
            kind = str(asked).removeprefix("minecraft:")
        else:
            kind = self.render()
        if kind == "solid":
            return
        self.notes.append(
            "the block has see-through pixels: use noOcclusion() in its code, or the game "
            "hides what is behind it" + self._layer_note(kind)
        )

    def _layer_note(self, kind: str) -> str:
        if self.spec.loader in _FORGES:
            return ""
        if self.spec.loader == "fabric":
            return f"; and put it in the {kind} render layer (BlockRenderLayerMap) in the client"
        return "; older versions also need its render type (cutout, or translucent for glass)"

    def _explain_shape(self) -> None:
        path = self.result.block_model_paths.get("")
        if path is None:
            return
        elements = json.loads(path.read_text(encoding="utf-8"))["elements"]
        low = np.min([element["from"] for element in elements], axis=0).clip(0, 16)
        high = np.max([element["to"] for element in elements], axis=0).clip(0, 16)
        if (low == 0).all() and (high == 16).all():  # noqa: PLR2004
            box = ""
        else:
            sides = ", ".join(f"{value:g}" for value in (*low, *high))
            box = f"; its collision is code too, about Block.box({sides})"
        self.notes.append(f"it is not a whole cube: use noOcclusion() in its code{box}")


class PlantExporter(BlockExporter):
    """A plant: crossed blades or one that lies or hangs (SPEC-038)."""

    @property
    def _drawn(self) -> list[str]:
        """The files of the drawings: the block itself or its stages."""
        stages = self.block.stages
        name = self.spec.name
        return [f"{name}_stage{i}" for i in range(len(stages))] or [name]

    def texture_files(self) -> list[Path]:
        """Every drawing; with stages, the one named after the block is a copy of the last."""
        files = super().texture_files()
        if not self.block.stages:
            return files
        return [path for path in files if path.stem != self.spec.name]

    def render(self) -> str:
        """Plants have empty pixels around them."""
        return "cutout" if self.block.render == "auto" else self.block.render

    def _blades(self, name: str) -> dict[str, Any]:
        shape = self.block.shape
        path = self.result.block_model_paths.get("")
        if path is not None:
            model = self.own_model(path)
            model["textures"] = dict.fromkeys(model["textures"], self.id(name))
        else:
            model = {"parent": f"minecraft:block/{shape}", "textures": {shape: self.id(name)}}
        if self.spec.loader in _FORGES:
            return {"render_type": f"minecraft:{self.render()}", **model}
        return model

    def _uppers(self) -> set[str]:
        return {p.stem for p in self.texture_files() if p.stem.endswith("_upper")}

    def models(self) -> list[PlannedFile]:
        """One model per drawing, the blockstate, and the flower pot."""
        name, block = self.spec.name, self.block
        names = [*self._drawn, *sorted(self._uppers())]
        names += [self._name(state) for state, look in block.states.items() if not look.is_main]
        files = [self.file(self._blades(own), "models", "block", own) for own in names]
        state = block.placement
        if state == "auto":
            state = "facing" if block.shape == "wall" else "simple"
        files.append(self.file(self._blockstate(state), "blockstates", name))
        if block.potted:
            pot = f"potted_{name}"
            model: dict[str, Any] = {
                "parent": "minecraft:block/flower_pot_cross",
                "textures": {"plant": self.id(self._drawn[-1])},
            }
            if self.spec.loader in _FORGES:
                model = {"render_type": "minecraft:cutout", **model}
            files.append(self.file(model, "models", "block", pot))
            shown = {"variants": {"": {"model": self.id(pot)}}}
            files.append(self.file(shown, "blockstates", pot))
        self._explain(state)
        return files

    def _is_cube(self, state: str | None) -> bool:
        return False

    def looks(self) -> list[tuple[Properties, str]]:
        """Ages and halves, or the states."""
        block = self.block
        if not block.stages and not block.is_tall:
            return super().looks()
        ages = block.growth()
        grown = [({AGE: str(age)}, self._drawn[stage]) for age, stage in enumerate(ages)]
        out: list[tuple[Properties, str]] = []
        for own, name in grown or [({}, self.spec.name)]:
            if not block.is_tall:
                out.append((own, self.id(name)))
                continue
            upper = f"{name}_upper"
            shown = self.id(upper) if upper in self._uppers() else _NOTHING
            out += [(own | {HALF: "lower"}, self.id(name)), (own | {HALF: "upper"}, shown)]
        return out

    def definitions(self) -> list[PlannedFile]:
        """A flat item: the plant, the top of a tall one, or its own icon."""
        if self.block.icon is not None:
            return super().definitions()
        last = self._drawn[-1]
        upper = f"{last}_upper"
        return self.flat_item(self.id(upper if upper in self._uppers() else last))

    def _explain(self, state: str) -> None:
        block, name = self.block, f"'{self.export.modid}:{self.spec.name}'"
        self.notes.append(f"register the block {name} and its item in the code")
        self.notes.append("a plant has no collision: use noCollission().noOcclusion() in its code")
        ages = block.growth()
        if ages:
            self.notes.append(f"its code needs the property 'age', from 0 to {len(ages) - 1}")
        if block.is_tall:
            self.notes.append("it takes 2 blocks: its code extends DoublePlantBlock ('half')")
        if state == "facing":
            self.notes.append("the block turns: its code needs the horizontal 'facing' property")
        for prop, values in block.properties().items():
            self.notes.append(f"its code needs the property '{prop}': {', '.join(values)}")
        if block.potted:
            self.notes.append(f"register the block 'potted_{self.spec.name}' too (FlowerPotBlock)")
        if self.spec.loader not in _FORGES:
            self.notes.append("its render type is code: cutout" + self._layer_note("cutout"))
