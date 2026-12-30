"""Where a texture's files live in the work dir: ``<workdir>/<name>/``."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from texture_gen.domain.export import MCMETA_SUFFIX
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face
from texture_gen.pipeline import ordered_faces

SPEC_SUFFIX = ".spec.json"
REPORT_SUFFIX = ".report.json"
PREVIEW_SUFFIX = "_preview.png"
EMISSIVE_SUFFIX = "_emissive.png"
BBMODEL_SUFFIX = ".bbmodel"
ITEM_MODEL_SUFFIX = ".item.json"
GIF_SUFFIX = ".gif"


def face_file(name: str, face: Face) -> str:
    """File name of one face: ``<name>.png`` for ``all``, else ``<name>_<face>.png``."""
    return f"{name}.png" if face is Face.ALL else f"{name}_{face}.png"


@dataclass(frozen=True)
class TextureFiles:
    """The files of one texture in ``folder``.

    Attributes:
        folder: The texture's folder.
        name: The spec name.
    """

    folder: Path
    name: str

    def faces(self, spec: TextureSpec) -> dict[Face, Path]:
        """Path of every face ``spec`` makes, in order (only ``all`` without ``compose.faces``)."""
        own = spec.compose.faces if spec.compose is not None else {}
        faces = ordered_faces(own) or [Face.ALL]
        return {face: self.folder / face_file(self.name, face) for face in faces}

    @property
    def emissive(self) -> Path:
        """The glowing layer of an entity (``<name>_emissive.png``, SPEC-020)."""
        return self.folder / f"{self.name}{EMISSIVE_SUFFIX}"

    @property
    def bbmodel(self) -> Path:
        """The Blockbench project of an entity painted on a model (SPEC-021)."""
        return self.folder / f"{self.name}{BBMODEL_SUFFIX}"

    @property
    def item_model(self) -> Path:
        """The 3D item in the game's format (SPEC-031)."""
        return self.folder / f"{self.name}{ITEM_MODEL_SUFFIX}"

    @property
    def gif(self) -> Path:
        """An animated texture playing (SPEC-029)."""
        return self.folder / f"{self.name}{GIF_SUFFIX}"

    @property
    def preview(self) -> Path:
        """The preview sheet."""
        return self.folder / f"{self.name}{PREVIEW_SUFFIX}"

    @property
    def report(self) -> Path:
        """The JSON report."""
        return self.folder / f"{self.name}{REPORT_SUFFIX}"

    @property
    def spec(self) -> Path:
        """The resolved spec, to reproduce the texture."""
        return self.folder / f"{self.name}{SPEC_SUFFIX}"


def mcmeta_file(texture: Path) -> Path:
    """The timing file of an animated texture, next to it."""
    return texture.with_name(f"{texture.name}{MCMETA_SUFFIX}")


def spec_json(spec: TextureSpec) -> str:
    """The spec as stable JSON: fields in declaration order, indent 2, final newline.

    Names keep the order they were written in: the order of the materials breaks ties when
    outlining, so sorting them would not reproduce the texture (SPEC-022).
    """
    data: Mapping[str, object] = spec.model_dump(mode="json")
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def sidecar_candidates(texture: Path) -> list[Path]:
    """Spec files that may describe ``texture``: ``<stem>.spec.json``, then without ``_<face>``."""
    stems = [texture.stem]
    for face in Face:
        suffix = f"_{face}"
        if face is not Face.ALL and texture.stem.endswith(suffix):
            stems.append(texture.stem.removesuffix(suffix))
    return [texture.with_name(f"{stem}{SPEC_SUFFIX}") for stem in stems]
