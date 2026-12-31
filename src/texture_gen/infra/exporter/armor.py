"""Worn armor in a mod: where each version of the game looks for it (SPEC-039)."""

from pathlib import Path
from typing import Any

from texture_gen.domain.armor import ArmorSpec
from texture_gen.infra.exporter.files import PlannedFile, read_json
from texture_gen.infra.exporter.kinds import KindExporter

_NUMBER = {"outer": 1, "leggings": 2}
_HUMANOID = {"outer": "humanoid", "leggings": "humanoid_leggings"}


class ArmorExporter(KindExporter):
    """The texture of a layer, with the name the game looks for."""

    folder = "models/armor"

    @property
    def armor(self) -> ArmorSpec:
        """What the texture is."""
        assert self.spec.armor is not None
        return self.spec.armor

    @property
    def lang_key(self) -> str | None:
        """None: the names are the ones of the items."""
        return None

    def _target(self) -> Path:
        material, layer = self.armor.material, self.armor.layer
        textures = self.assets / "textures"
        if layer == "full":
            return textures / "item" / "armor" / f"{material}.png"
        if self.rules.equipment is not None:
            return textures / "entity" / "equipment" / _HUMANOID[layer] / f"{material}.png"
        return textures / "models" / "armor" / f"{material}_layer_{_NUMBER[layer]}.png"

    def textures(self) -> list[PlannedFile]:
        """The one texture."""
        (texture, *others) = self.result.texture_paths
        if others:
            self.notes.append("worn armor does not glow by itself: the emissive layer stays out")
        return [PlannedFile(self._target(), texture.read_bytes())]

    def models(self) -> list[PlannedFile]:
        """The file that describes the armor, from Minecraft 1.21.2 on."""
        layer, name = self.armor.layer, f"{self.export.modid}:{self.armor.material}"
        if layer == "full":
            self.notes.append(
                f"it has 3D parts: animate or export {self.result.model_path} with anima3d "
                "(GeckoLib, use 'armor'); the game's own armor cannot show them"
            )
            return []
        if self.rules.equipment is None:
            self._explain_code(name)
            return []
        self.notes.append(f"the armor items need the equipment asset '{name}' in the code")
        path = self.rules.equipment.split("/")
        file = self.file({}, *path, self.armor.material)
        found = read_json(file.path)
        layers: dict[str, Any] = {}
        if isinstance(found, dict) and isinstance(found.get("layers"), dict):
            layers = dict(found["layers"])
        layers.setdefault(_HUMANOID[layer], [{"texture": name}])
        data = {**(found if isinstance(found, dict) else {}), "layers": layers}
        return [self.file(data, *path, self.armor.material, replaces=found)]

    def _explain_code(self, name: str) -> None:
        self.notes.append(f"register the armor material '{name}' in the code: its name finds this")
        if self.spec.loader == "fabric" and self._target().is_relative_to(self.assets):
            self.notes.append(
                "Fabric before Minecraft 1.20.5 looks for it in assets/minecraft/textures/models/"
                "armor/, or draw it with ArmorRenderer"
            )
