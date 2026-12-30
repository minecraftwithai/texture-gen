"""Particles in a mod: images, the game's list and the numbers of the motion (SPEC-040)."""

from pathlib import Path
from typing import Any

from texture_gen.domain.particle import FORMAT, ParticleSpec
from texture_gen.infra.exporter.files import PlannedFile
from texture_gen.infra.exporter.kinds import KindExporter

MOTION = "particle_motion"
"""Folder of the numbers of the motion, in the mod's assets."""


class ParticleExporter(KindExporter):
    """One image or several, and the files that name them."""

    folder = "particle"

    @property
    def particle(self) -> ParticleSpec:
        """Its frames and motion."""
        return self.spec.particle or ParticleSpec()

    @property
    def lang_key(self) -> str | None:
        """None: a particle has no name in the game."""
        return None

    def _images(self) -> list[tuple[str, Path]]:
        """Name and file of each frame, in order."""
        name, paths = self.spec.name, {p.stem: p for p in self.texture_files()}
        count = len(self.particle.frames)
        if count <= 1:
            return [(name, paths[name])]
        return [(own, paths[own]) for own in (f"{name}_{i}" for i in range(count))]

    def textures(self) -> list[PlannedFile]:
        """The frames; a single one has the name of the particle."""
        folder = self.assets / "textures" / self.folder
        return [
            PlannedFile(folder / f"{name}.png", path.read_bytes()) for name, path in self._images()
        ]

    def models(self) -> list[PlannedFile]:
        """The list the game reads and, with a motion, its numbers."""
        modid, name = self.export.modid, self.spec.name
        textures = [f"{modid}:{own}" for own, _ in self._images()]
        files = [self.file({"textures": textures}, "particles", name)]
        self.notes.append(f"register the particle type '{modid}:{name}' in the code")
        if self.particle.motion is None:
            return files
        numbers: dict[str, Any] = self.particle.motion.model_dump(mode="json")
        files.append(self.file({"format": FORMAT, **numbers}, MOTION, name))
        self.notes.append(
            f"the game ignores {MOTION}/{name}.json: it has the numbers of the motion, for the "
            "code (or a library) that plays the effect as in the preview"
        )
        return files
