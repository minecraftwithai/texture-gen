"""``TextureService``: the facade every adapter calls (CLI and MCP behave the same)."""

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import ValidationError

from texture_gen.application.block_files import ANY_MOD, block_models, json_text
from texture_gen.application.layout import (
    SPEC_SUFFIX,
    TextureFiles,
    mcmeta_file,
    sidecar_candidates,
    spec_json,
)
from texture_gen.application.ports import Exporter
from texture_gen.application.screens import Screens
from texture_gen.core.animation import is_still
from texture_gen.core.color.presets import get_preset, list_presets
from texture_gen.core.compose import vanilla_patterns
from texture_gen.core.model import (
    GECKOLIB_BONES,
    crop_parts,
    describe_model,
    hold_model,
    item_model,
    list_models,
    model_info,
    parse_bbmodel,
    part_corners,
    posed,
    resolve_model,
    to_bbmodel,
    with_armor,
    with_texture,
)
from texture_gen.core.patch import apply_patch
from texture_gen.core.preprocess import list_removers, prepare_reference, register_remover
from texture_gen.core.preview import (
    block_sheet,
    compose_sheet,
    entity_panels,
    entity_sheet,
    gif_frames,
    item_sheet,
)
from texture_gen.core.preview.effect import film
from texture_gen.core.preview.model3d import model_views
from texture_gen.core.reference import analysis_sheet, cluster_colors
from texture_gen.core.sprite import (
    LoadSprite,
    expand_sprites,
    fewer_colors,
    import_sheet,
    read_drawings,
    sprite_from_pixels,
)
from texture_gen.core.validation import ValidationContext, validate
from texture_gen.core.vanilla import color_counts
from texture_gen.domain.animation import Animation, frame_compose
from texture_gen.domain.catalog import PaletteInfo
from texture_gen.domain.chat import ChatImage
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.compose import ComposeSpec
from texture_gen.domain.export import ExportResult
from texture_gen.domain.gui import sheet_data
from texture_gen.domain.hand import HeldModel
from texture_gen.domain.model import ModelImport, ModelInfo, ModelSource, ModelSpec, Vec3
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.reference import ReferenceAnalysis, ReferenceColor
from texture_gen.domain.report import Issue, Report, TextureResult
from texture_gen.domain.screen import Override, ScreenResult, ScreenSpec
from texture_gen.domain.sketch import rewrite_sketches, sketches
from texture_gen.domain.spec import ExportSpec, ReferenceSpec, TextureSpec
from texture_gen.domain.sprite import (
    MAX_SPRITE_COLORS,
    MAX_SPRITE_SIDE,
    Sprite,
    SpriteImport,
    SpriteShape,
)
from texture_gen.domain.target import GameTarget, rules_for
from texture_gen.domain.types import Face, Mode, RGBAImage, Severity, TextureKind
from texture_gen.domain.vanilla import (
    VanillaDownload,
    VanillaTextureInfo,
    VanillaTextureList,
    is_entity_texture,
)
from texture_gen.errors import ExportError, GenerationError, SpecError
from texture_gen.infra.clipboard import (
    Clipboard,
    ClipboardUnavailableError,
    image_folders,
    recent_images,
)
from texture_gen.infra.exporter import AssetsExporter
from texture_gen.infra.image_io import load_image, save_gif, save_png
from texture_gen.infra.rembg_remover import RembgRemover
from texture_gen.infra.vanilla import VanillaKind, VanillaLibrary
from texture_gen.pipeline import (
    PipelineContext,
    build_pipeline,
    build_review_pipeline,
    resolve_spec,
    shown_model,
    start_context,
)

DEFAULT_WORKDIR = Path("out")
"""Work dir used when none is given: ``./out/<name>/``."""
MAX_VANILLA_DRAWING = 32
"""Largest vanilla texture also returned as rows of text."""
MAX_IMPORT_COLORS = 64
"""Most colors ``import_pixel_art`` can be asked for."""
DRAWING_GUIDE = Path(__file__).with_name("drawing_guide.md")
"""The art guide served to Claude (package data)."""
VANILLA_PREVIEWS = "_vanilla"
"""Subfolder of the work dir with the previews of vanilla textures."""
SPRITES = "_sprites"
"""Subfolder of the work dir with the imported drawings (SPEC-025)."""
IMAGES = "_images"
"""Subfolder of the work dir with the images taken from the chat (SPEC-032)."""
MODELS = "_models"
"""Subfolder of the work dir with the imported Blockbench models (SPEC-030)."""
MAX_PROJECT_BYTES = 64 * 1024 * 1024
ENV_VERSION = "TEXGEN_MINECRAFT_VERSION"
"""Minecraft version of the user's mod (SPEC-036)."""
ENV_LOADER = "TEXGEN_MOD_LOADER"
"""Its mod loader: forge, neoforge or fabric."""
REFERENCE_PREVIEWS = "_reference"
"""Subfolder of the work dir with the reference analysis sheets (SPEC-019)."""


def register_rembg() -> None:
    """Register the rembg background remover (``reference.background='rembg'``).

    Without the ``bg`` extra, using it fails with an install hint. Safe to call more than once.
    """
    if "rembg" not in list_removers():
        register_remover("rembg")(RembgRemover)


register_rembg()


def target_from_env(environ: Mapping[str, str]) -> GameTarget:
    """The target set for the whole tool (see :data:`ENV_VERSION` and :data:`ENV_LOADER`).

    Raises:
        SpecError: Not a version number, a version that is too old or an unknown loader.
    """
    version, loader = environ.get(ENV_VERSION) or None, environ.get(ENV_LOADER) or None
    try:
        target = GameTarget.model_validate({"version": version, "loader": loader})
    except ValidationError as exc:
        msg = (
            f"{ENV_VERSION}={version!r} or {ENV_LOADER}={loader!r} is not valid: use a version "
            "such as '1.20.1' and 'forge', 'neoforge' or 'fabric'"
        )
        raise SpecError(msg) from exc
    rules_for(target.version)
    return target


def _read_texture(path: Path) -> RGBAImage:
    if not path.is_file():
        msg = f"texture not found: {path}. Pass the path of a PNG made by generate"
        raise SpecError(msg)
    return load_image(path)


def _finished(ctx: PipelineContext) -> tuple[Report, RGBAImage]:
    if ctx.report is None or ctx.preview is None:  # pragma: no cover - the builders add both
        msg = "the pipeline ended without a report or a preview"
        raise GenerationError(msg)
    return ctx.report, ctx.preview


def _read_project(path: Path) -> object:
    """The JSON of a Blockbench project.

    Raises:
        SpecError: No such file, too large, or not JSON.
    """
    if not path.is_file():
        msg = f"model not found: {path}. Pass the path of a .bbmodel saved by Blockbench"
        raise SpecError(msg)
    if path.stat().st_size > MAX_PROJECT_BYTES:
        msg = f"{path} is larger than {MAX_PROJECT_BYTES // 1024 // 1024} MB"
        raise SpecError(msg)
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        msg = f"{path} is not a Blockbench project (.bbmodel): it is not JSON"
        raise SpecError(msg) from exc


def _painted_project(model: ModelSpec, texture: bytes) -> dict[str, Any] | None:
    """The project a model came from, painted again; ``None`` when there is none (any more)."""
    if model.source is None or not model.source.path.is_file():
        return None
    data = _read_project(model.source.path)
    count = len(data.get("textures") or [0]) if isinstance(data, dict) else 0
    if not isinstance(data, dict) or model.source.texture >= count:
        return None
    return with_texture(data, model.source.texture, texture)


def _source_missing(path: Path) -> Issue:
    return Issue(
        severity=Severity.WARNING,
        code="MODEL_SOURCE_MISSING",
        message=f"{path} is gone: the .bbmodel was built again, without its animations",
        hint="Call import_model again with the original file",
    )


def _with_issue(report: Report, issue: Issue) -> Report:
    order = list(Severity)[::-1]
    issues = sorted((*report.issues, issue), key=lambda item: order.index(item.severity))
    return report.model_copy(update={"issues": tuple(issues)})


def _model_sheet(model: ModelSpec, atlas: RGBAImage | None) -> RGBAImage:
    """The atlas and the model in 3D (in gray, when it has no texture yet)."""
    if atlas is None:
        atlas = np.full((*model.atlas, 4), (160, 160, 168, 255), dtype=np.uint8)
    return compose_sheet([*entity_panels(atlas), model_views(atlas, model)])


def _part_bounds(model: ModelSpec) -> dict[str, tuple[Vec3, Vec3]]:
    """Lowest and highest corner of every part, turned as it stands."""
    bounds = {}
    for part in posed(model).parts:
        corners = part_corners(part)
        low, high = np.round(corners.min(axis=0), 1), np.round(corners.max(axis=0), 1)
        bounds[part.name] = (
            (float(low[0]), float(low[1]), float(low[2])),
            (float(high[0]), float(high[1]), float(high[2])),
        )
    return bounds


class TextureService:
    """Use cases of texture-gen: generate, patch, validate, export and the catalogs.

    Each texture is written to ``<workdir>/<name>/``: the face PNGs (``<name>.png`` or
    ``<name>_<face>.png``), ``<name>_preview.png``, ``<name>.report.json`` and
    ``<name>.spec.json`` (the resolved spec, which reproduces the texture byte for byte).
    """

    def __init__(
        self,
        workdir: Path = DEFAULT_WORKDIR,
        exporter: Exporter | None = None,
        vanilla: VanillaLibrary | None = None,
        clipboard: Clipboard | None = None,
        target: GameTarget | None = None,
    ) -> None:
        """Create the service.

        Args:
            workdir: Folder that receives one subfolder per texture.
            exporter: Writes into a mod's assets; by default the one of SPEC-010.
            vanilla: The user's Minecraft textures; by default found from the environment.
            clipboard: Where the images pasted in the chat are taken from.
            target: Minecraft version and mod loader of the specs that do not say; by default
                from ``TEXGEN_MINECRAFT_VERSION`` and ``TEXGEN_MOD_LOADER``.

        Raises:
            SpecError: The version or the loader set in the environment is not valid.
        """
        self._workdir = Path(workdir)
        self._exporter = exporter or AssetsExporter()
        self._vanilla = vanilla or VanillaLibrary.from_env(os.environ)
        self._clipboard = clipboard or Clipboard()
        self._target = target or target_from_env(os.environ)

    def generate(self, spec: TextureSpec) -> TextureResult:
        """Make the texture described by ``spec`` and write its files.

        Args:
            spec: What to make.

        Returns:
            The texture and preview paths, and the report (with the resolved spec).

        Raises:
            SpecError: The spec cannot be resolved (e.g. unknown downscale method).
            GenerationError: A pipeline stage failed; ``stage`` names it.
            ExportError: A file cannot be written.
        """
        aimed = self._aim(spec)
        resolved = resolve_spec(self._pin_compose(self._pin_vanilla(self._expand(aimed))))
        result = self._make(resolved, TextureFiles(self._workdir / resolved.name, resolved.name))
        if resolved.export is None:
            return result
        return result.model_copy(update={"exported": self.export(result, resolved.export)})

    def _make(self, resolved: TextureSpec, files: TextureFiles) -> TextureResult:
        pipeline = build_pipeline(
            resolved,
            load_image=load_image,
            load_vanilla=self._vanilla.read_texture,
            load_animation=self._vanilla.read_animation,
        )
        start = replace(start_context(resolved), other_layer=self._other_layer(resolved))
        ctx = pipeline.run(start)
        return self._write(files, resolved, ctx, files.faces(resolved))

    def _other_layer(self, spec: TextureSpec) -> RGBAImage | None:
        """The texture of the other half of the same armor, when it was made (the newest)."""
        armor = spec.armor
        if armor is None or armor.layer == "full":
            return None
        found = []
        for path in self._workdir.glob(f"*/*{SPEC_SUFFIX}"):
            text = path.read_text(encoding="utf-8")
            if f'"material": "{armor.material}"' not in text:
                continue
            try:
                other = TextureSpec.model_validate_json(text)
            except ValidationError:  # written by another version of the tool
                continue
            texture = path.with_name(f"{other.name}.png")
            worn = other.armor
            if worn is None or worn.material != armor.material or not texture.is_file():
                continue
            if worn.layer not in (armor.layer, "full"):
                found.append((path.stat().st_mtime, texture))
        return load_image(max(found)[1]) if found else None

    def convert(
        self, image: Path, kind: TextureKind, name: str, size: int = 16, max_colors: int = 6
    ) -> TextureResult:
        """Turn a reference image into a texture with the default rules (a shortcut of generate).

        Builds a ``mode='reference'`` spec whose palette is extracted from the image.

        Args:
            image: The reference image.
            kind: Item or block.
            name: Texture name, snake_case.
            size: Texture size in pixels (16 and 32 are the game's).
            max_colors: Colors extracted from the image (2-64).

        Returns:
            Same as :meth:`generate`.

        Raises:
            SpecError: An argument is invalid (the message names it).
            GenerationError: A pipeline stage failed.
        """
        data = {
            "name": name,
            "kind": kind,
            "size": size,
            "mode": "reference",
            "reference": {"path": Path(image)},
            "palette": {"extract": True, "max_colors": max_colors},
        }
        try:
            spec = TextureSpec.model_validate(data)
        except ValidationError as exc:
            msg = f"invalid convert arguments: {' '.join(str(exc).split())}"
            raise SpecError(msg) from exc
        return self.generate(spec)

    def patch(
        self, texture: Path, edits: list[PixelEdit], spec: TextureSpec | None = None
    ) -> TextureResult:
        """Edit pixels of a generated texture, then refresh its preview, report and spec file.

        The edits are added to ``edits`` in the spec file, so generating it again keeps them. An
        animated texture is made again, with the edits on the drawing of every frame.

        Args:
            texture: A face PNG made by :meth:`generate` (it is overwritten).
            edits: Pixel edits, applied in order.
            spec: The texture's spec; by default ``<name>.spec.json`` next to it.

        Returns:
            The result of the whole texture (every face), with the new report.

        Raises:
            SpecError: No spec, a file that is not a face of the spec, or an edit off the canvas.
            GenerationError: Revalidation failed.
        """
        texture = Path(texture)
        resolved = resolve_spec(spec if spec is not None else self._sidecar(texture))
        files = TextureFiles(texture.parent, resolved.name)
        paths = files.faces(resolved)
        face = self._face_of(texture, paths)
        faces = {key: _read_texture(path) for key, path in paths.items()}
        saved = (*resolved.edits.get(face, ()), *edits)
        resolved = resolved.model_copy(update={"edits": {**resolved.edits, face: saved}})
        if resolved.animation is not None or sketches(resolved):
            solid = resolved.compose is not None and resolved.compose.model is not None
            own_size = solid or resolved.gui is not None
            shape = faces[face].shape if own_size else (resolved.size, resolved.size, 4)
            apply_patch(np.zeros(shape, dtype=np.uint8), edits)
            return self._make(resolved, files)
        faces[face] = apply_patch(faces[face], edits)
        start = replace(
            start_context(resolved), faces=faces, other_layer=self._other_layer(resolved)
        )
        review = build_review_pipeline(
            resolved, load_image=load_image, load_vanilla=self._vanilla.read_texture
        )
        ctx = review.run(start)
        return self._write(files, resolved, ctx, paths)

    def validate(self, texture: Path, kind: TextureKind) -> Report:
        """Measure a PNG and run the validation rules (no palette, nothing written).

        Args:
            texture: The PNG to check.
            kind: Item, block or entity: decides which metrics and rules apply.

        Returns:
            The report (``spec`` is null).

        Raises:
            SpecError: The file does not exist.
            ReferenceImageError: The file is not a readable image.
        """
        return validate(_read_texture(Path(texture)), ValidationContext(kind=kind))

    def models(self, name: str | None = None) -> list[ModelInfo]:
        """The models a compose spec can paint, with their face rectangles.

        Args:
            name: Only this one; by default the vanilla ones and the imported ones.

        Raises:
            SpecError: No model has that name.
        """
        if name is not None:
            return [self._model_info(name)]
        return [self._model_info(known) for known in (*list_models(), *self._imported_models())]

    def import_model(
        self, path: Path, name: str, parts: tuple[str, ...] = (), texture: str | None = None
    ) -> ModelImport:
        """Open a Blockbench project to paint it, change it or take parts of it (SPEC-030).

        The model is saved in ``<workdir>/_models/`` and its texture as a sprite of the same name.

        Args:
            path: The ``.bbmodel``.
            name: Name for ``compose.model`` and for the ``sprite`` with the texture, snake_case.
            parts: Only these parts, with a smaller texture. Empty: the whole model.
            texture: Which texture to paint, when the project has several.

        Returns:
            The parts, what was left out and a sheet with the atlas and the model in 3D.

        Raises:
            SpecError: Not a readable project, a taken name, or an unknown part or texture.
        """
        if re.fullmatch(SNAKE_CASE, name) is None or name in list_models():
            msg = f"name must be snake_case and not one of the game's models, got {name!r}"
            raise SpecError(msg)
        data = _read_project(Path(path))
        found = parse_bbmodel(data, texture)
        folder, notes = self._workdir / MODELS, list(found.notes)
        copy = (folder / f"{name}.bbmodel").absolute()
        model, atlas = found.model, found.atlas
        folder.mkdir(parents=True, exist_ok=True)
        if parts:
            model, atlas = crop_parts(model, atlas, parts)
            copy.unlink(missing_ok=True)
        else:
            source = ModelSource(path=copy, texture=found.texture_index)
            model = model.model_copy(update={"source": source})
            _write_text(copy, json.dumps(data))
        sprite = self._save_texture(name, atlas, notes)
        _write_text(folder / f"{name}.json", model.model_dump_json(indent=2) + "\n")
        preview = folder / f"{name}_preview.png"
        save_png(_model_sheet(model, atlas), preview)
        return ModelImport(
            model=describe_model(name, model, sprite),
            bounds=_part_bounds(model),
            animations=() if parts else found.animations,
            notes=tuple(notes),
            preview_path=preview,
        )

    def _save_texture(self, name: str, atlas: RGBAImage | None, notes: list[str]) -> str | None:
        """Save the texture of a model as the sprite ``name``; ``None`` when it has none."""
        path = self._workdir / SPRITES / f"{name}.json"
        if atlas is None or not (atlas[..., 3] > 0).any():
            path.unlink(missing_ok=True)
            return None
        simple = fewer_colors(atlas, MAX_SPRITE_COLORS)
        if simple is not atlas:
            notes.append(f"the texture had too many colors: reduced to {MAX_SPRITE_COLORS}")
        sprite = sprite_from_pixels(name, simple)
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_text(path, sprite.model_dump_json(indent=2) + "\n")
        return name

    def _imported_models(self) -> list[str]:
        return sorted(path.stem for path in (self._workdir / MODELS).glob("*.json"))

    def _imported_model(self, name: str) -> ModelSpec:
        known = self._imported_models()
        if name not in known:
            imported = f", or an imported one: {', '.join(known)}" if known else ""
            msg = (
                f"unknown model {name!r}: use one of {', '.join(list_models())}{imported}. "
                "import_model opens a .bbmodel"
            )
            raise SpecError(msg)
        text = (self._workdir / MODELS / f"{name}.json").read_text(encoding="utf-8")
        return ModelSpec.model_validate_json(text)

    def _model_info(self, name: str) -> ModelInfo:
        if name in list_models():
            return model_info(name)
        painted = (self._workdir / SPRITES / f"{name}.json").is_file()
        return describe_model(name, self._imported_model(name), name if painted else None)

    def analyze_reference(
        self, image: Path, colors: int = 6, kind: TextureKind = TextureKind.ITEM
    ) -> ReferenceAnalysis:
        """Split a reference image into numbered color groups (SPEC-019).

        The image is prepared as in mode='reference' (items: background removed and cropped;
        blocks: the whole image). Use the groups as ``'ref:N'`` colors and in ``region`` shapes
        of a compose spec with ``compose.reference``. The sheet goes to ``<workdir>/_reference/``.

        Args:
            image: The reference image.
            colors: Groups wanted (2-16; fewer if the image has fewer colors).
            kind: Item (and entity) or block: decides how the image is prepared.

        Returns:
            The groups, largest first, and the path of the preview sheet.

        Raises:
            SpecError: ``colors`` out of range.
            ReferenceImageError: The image cannot be read or nothing visible is left.
        """
        if not 2 <= colors <= 16:  # noqa: PLR2004
            msg = f"colors must be between 2 and 16, got {colors}"
            raise SpecError(msg)
        image = Path(image)
        prep_kind = TextureKind.BLOCK if kind is TextureKind.BLOCK else TextureKind.ITEM
        prepared = prepare_reference(load_image(image), ReferenceSpec(path=image), prep_kind)
        clusters = cluster_colors(prepared, colors)
        preview = self._workdir / REFERENCE_PREVIEWS / f"{image.stem}_{kind}_analysis.png"
        save_png(analysis_sheet(prepared, clusters), preview)
        return ReferenceAnalysis(
            path=image,
            colors=tuple(
                ReferenceColor(index=i, color=color, share=round(share, 4))
                for i, (color, share) in enumerate(
                    zip(clusters.colors, clusters.shares, strict=True)
                )
            ),
            preview_path=preview,
        )

    def import_pixel_art(
        self,
        image: Path,
        name: str,
        kind: TextureKind = TextureKind.ITEM,
        colors: int | None = None,
        pixels: int | None = None,
    ) -> SpriteImport:
        """Read the drawings of a pixel art image, pixel by pixel, to edit them (SPEC-025).

        Each one is saved in ``<workdir>/_sprites/`` and can be used by name in a ``sprite`` layer.

        Args:
            image: The image, at any enlargement; it may hold several drawings.
            name: Sprite name, snake_case; ``_1``, ``_2``... are added for several drawings.
            kind: Item or entity: the background is removed; block: the whole image is taken.
            colors: Most colors per drawing (2-64); by default all of them, or 20 when the pixels
                had to be measured.
            pixels: Pixels on the longest side of each drawing (4-256), when the measure is wrong.

        Returns:
            The drawings, left to right, and a sheet of the image next to what was read.

        Raises:
            SpecError: An argument is out of range.
            ReferenceImageError: The image cannot be read or is not pixel art.
        """
        if re.fullmatch(SNAKE_CASE, name) is None:
            msg = f"name must be snake_case (e.g. 'ogre_club'), got {name!r}"
            raise SpecError(msg)
        limits = (("colors", colors, 2, MAX_IMPORT_COLORS), ("pixels", pixels, 4, MAX_SPRITE_SIDE))
        for label, value, least, most in limits:
            if value is not None and not least <= value <= most:
                msg = f"{label} must be between {least} and {most}, got {value}"
                raise SpecError(msg)
        found = read_drawings(
            load_image(Path(image)), colors=colors, pixels=pixels, whole=kind is TextureKind.BLOCK
        )
        names = [name] if len(found) == 1 else [f"{name}_{i + 1}" for i in range(len(found))]
        sprites = tuple(
            sprite_from_pixels(own, drawing.pixels)
            for own, drawing in zip(names, found, strict=True)
        )
        folder = self._workdir / SPRITES
        preview = folder / f"{name}_import.png"
        save_png(import_sheet(found), preview)
        for sprite in sprites:
            _write_text(folder / f"{sprite.name}.json", sprite.model_dump_json(indent=2) + "\n")
        return SpriteImport(sprites=sprites, preview_path=preview)

    def chat_image(self) -> ChatImage:
        """The image the user just copied to paste it in the chat (SPEC-032).

        A chat does not give its images to the tools, but whoever pastes an image copied it
        before, so it is still in the clipboard. It is saved in ``<workdir>/_images/``, by its
        content: the same image is the same file. A copied file is used where it is. Without an
        image, the ones saved in the last day are listed (names, sizes and dates only).

        Raises:
            ReferenceImageError: The copied image is too large or damaged.
        """
        notes = []
        try:
            copied = self._clipboard.read()
        except ClipboardUnavailableError as exc:
            copied, notes = None, [str(exc)]
        if copied is None:
            recent = tuple(recent_images(image_folders(Path.home())))
            asked = "ask the user to copy the image again (Ctrl+C) or to save it and tell its path"
            notes.append(
                f"no image is copied: if it is one of 'recent', use its path; else {asked}"
                if recent
                else f"no image is copied and none was saved in the last day: {asked}"
            )
            return ChatImage(recent=recent, notes=tuple(notes))
        path = copied.file
        if copied.data is not None:
            path = self._keep_image(copied.data)
        assert path is not None
        height, width = load_image(path).shape[:2]
        return ChatImage(path=path, width=width, height=height)

    def _keep_image(self, data: bytes) -> Path:
        folder = self._workdir / IMAGES
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete_on_close=False) as raw:
            raw.write(data)
            raw.close()
            img = load_image(Path(raw.name))
        path = folder / f"chat_{hashlib.sha256(img.tobytes()).hexdigest()[:8]}.png"
        save_png(img, path)
        return path

    def export(self, result: TextureResult, export: ExportSpec) -> ExportResult:
        """Write a generated texture into a mod's assets (SPEC-010).

        Raises:
            ExportError: The export failed; nothing was written.
        """
        spec = result.report.spec
        if spec is not None:
            aimed = self._aim(spec)
            solid = result.item_model_path is not None or result.block_model_paths
            if spec.rules != aimed.rules and solid:
                msg = (
                    f"{spec.name!r} was made for another Minecraft version: generate it again "
                    "before exporting"
                )
                raise ExportError(msg)
            report = result.report.model_copy(update={"spec": aimed})
            result = result.model_copy(update={"report": report})
        return self._exporter.export(result, export)

    def preview_screen(
        self, screen: ScreenSpec | str, overrides: Mapping[str, Override] | None = None
    ) -> ScreenResult:
        """Put a screen together and see it as in the game (SPEC-042).

        Args:
            screen: The screen, or the name of one made before.
            overrides: Other states, texts or values by element id, only for this preview.

        Raises:
            SpecError: An element, piece, state or icon that does not exist or does not fit.
            VanillaError: The user's game, which has the font, is not available.
        """
        screens = self._screens()
        spec = screens.saved(screen) if isinstance(screen, str) else screen
        return screens.preview(spec, overrides)

    def _screens(self) -> Screens:
        return Screens(self._workdir, self._vanilla, self._target.version)

    def export_texture(self, name: str, export: ExportSpec) -> ExportResult:
        """The same for a texture or a screen made before, by name.

        Args:
            name: The ``name`` of its spec.
            export: Mod id, resources folder and options.

        Returns:
            The files created, updated, already right and left alone, and what is left to do.

        Raises:
            SpecError: No texture with that name in the work dir.
            ExportError: The export failed; nothing was written.
        """
        screen = self._screens().data(name)
        if screen is not None:
            return self._exporter.export_screen(name, screen, export)
        return self.export(self._generated(name), export)

    def _generated(self, name: str) -> TextureResult:
        """What :meth:`generate` left in the work dir."""
        files = TextureFiles(self._workdir / name, name)
        made = sorted(path.parent.name for path in self._workdir.glob(f"*/*{SPEC_SUFFIX}"))
        if name not in made:
            listed = ", ".join(made) or "none yet"
            msg = f"no generated texture named {name!r}: {listed}. Call generate_texture first"
            raise SpecError(msg)
        spec = TextureSpec.model_validate_json(files.spec.read_text(encoding="utf-8"))
        textures = [*files.faces(spec).values(), *files.sketches(spec).values()]
        textures += files.particle_of(spec)
        models = files.block_models(spec)
        missing = [path.name for path in (*textures, *models.values()) if not path.is_file()]
        if missing:
            msg = f"{', '.join(missing)} is gone: generate {name!r} again"
            raise SpecError(msg)
        report = Report.model_validate_json(files.report.read_text(encoding="utf-8"))
        extra = [files.emissive] if files.emissive.is_file() else []
        return TextureResult(
            texture_paths=(*textures, *extra),
            preview_paths=(files.preview,),
            report=report.model_copy(update={"spec": spec}),
            animation_path=files.gif if files.gif.is_file() else None,
            model_path=files.bbmodel if files.bbmodel.is_file() else None,
            item_model_path=files.item_model if files.item_model.is_file() else None,
            block_model_paths=models,
            gui_path=files.gui if spec.gui is not None else None,
        )

    def schema(self) -> dict[str, Any]:
        """JSON Schema of ``TextureSpec``, with a description on every field."""
        return TextureSpec.json_schema()

    def drawing_guide(self) -> str:
        """The art guide for drawing textures as grids, in Markdown (SPEC-022)."""
        return DRAWING_GUIDE.read_text(encoding="utf-8")

    def palettes(self) -> list[PaletteInfo]:
        """The palette presets, sorted by name."""
        return [PaletteInfo(name=name, ramps=get_preset(name).ramps) for name in list_presets()]

    def vanilla_textures(
        self,
        contains: str = "",
        kind: VanillaKind | None = None,
        version: str | None = None,
    ) -> VanillaTextureList:
        """Vanilla texture names of the user's Minecraft, filtered by substring and kind.

        Raises:
            VanillaError: The game (or that version) is not available.
        """
        resolved = self._vanilla.resolve_version(version or self._target.version)
        names = self._vanilla.list_textures(resolved, contains, kind)
        return VanillaTextureList(version=resolved, textures=tuple(names))

    def vanilla_texture(self, texture: str, version: str | None = None) -> VanillaTextureInfo:
        """A vanilla texture's colors (most used first) and a preview sheet of it.

        The sheet is written to ``<workdir>/_vanilla/``.

        Raises:
            VanillaError: The game, the version or the texture is not available.
        """
        resolved = self._vanilla.resolve_version(version or self._target.version)
        img = self._vanilla.read_texture(texture, resolved)
        strip = self._vanilla.read_animation(texture, resolved)
        if is_entity_texture(texture) or texture.startswith("gui/"):
            sheet = entity_sheet(img)
        elif texture.startswith(("item/", "particle/")):
            sheet = item_sheet(img)
        else:
            sheet = block_sheet({Face.ALL: img})
        preview = self._workdir / VANILLA_PREVIEWS / f"{texture.replace('/', '_')}_preview.png"
        save_png(sheet, preview)
        return VanillaTextureInfo(
            texture=texture,
            version=resolved,
            size=max(img.shape[:2]),
            frames=1 if strip is None else len(strip.frames),
            colors=tuple(color_counts(img)),
            drawing=self._vanilla_sprite(texture, img),
            preview_path=preview,
        )

    def download_minecraft(self, version: str | None = None) -> VanillaDownload:
        """Download the official Minecraft client (from Mojang) to read its textures.

        Nothing is downloaded when that version is already on disk.

        Raises:
            VanillaError: Unknown version, failed download or wrong checksum.
        """
        return self._vanilla.download(version)

    # ------------------------------------------------------------------ helpers

    @property
    def target(self) -> GameTarget:
        """The Minecraft version and mod loader used when a spec does not say."""
        return self._target

    def _aim(self, spec: TextureSpec) -> TextureSpec:
        """Write the target in the spec, and take the game's textures from that version."""
        own = spec.target or GameTarget()
        target = GameTarget(
            version=own.version or self._target.version, loader=own.loader or self._target.loader
        )
        if target == GameTarget():
            return spec
        rules_for(target.version)
        update: dict[str, Any] = {"target": target}
        if target.version is not None:
            for name in ("compose", "vanilla"):
                source = getattr(spec, name)
                if source is not None and source.version is None:
                    update[name] = source.model_copy(update={"version": target.version})
        return spec.model_copy(update=update)

    def _expand(self, spec: TextureSpec) -> TextureSpec:
        """Replace the names of sprites and models by what they are: the saved spec stands alone."""
        if spec.compose is None:
            return spec
        canvas = (spec.size, spec.size)
        model = spec.compose.model
        if isinstance(model, str) and model not in list_models():
            model = self._imported_model(model)
            own = spec.compose.model_copy(update={"model": model})
            spec = spec.model_copy(update={"compose": own})
        if spec.armor is not None and isinstance(model, ModelSpec):
            model = with_armor(model)
            assert spec.compose is not None
            own = spec.compose.model_copy(update={"model": model})
            spec = spec.model_copy(update={"compose": own})
        if model is not None:
            canvas = resolve_model(model, small=spec.kind is not TextureKind.ENTITY).atlas
        assert spec.compose is not None
        version = spec.compose.version

        def load(shape: SpriteShape) -> Sprite:
            if "/" not in shape.name:
                return self._saved_sprite(shape.name)
            img = self._vanilla.read_texture(shape.name, version)
            if shape.box is not None and shape.name.startswith("gui/"):
                x, y, width, height = shape.box  # a whole sheet has too many colors for a legend
                only = np.zeros_like(img)
                part = slice(y, y + height), slice(x, x + width)
                only[part] = img[part]
                img = only
            return sprite_from_pixels(shape.name, img)

        compose = expand_sprites(spec.compose, canvas, load)
        animation = spec.animation
        if isinstance(animation, Animation):
            frames = []
            for frame in animation.frames:  # each one may add colors to the shared legend
                own = expand_sprites(
                    frame_compose(compose, frame.model_copy(update={"replace": False})),
                    canvas,
                    load,
                )
                compose = compose.model_copy(update={"legend": own.legend})
                layers = own.layers[len(compose.layers) :]
                faces = {face: own.faces[face][len(compose.faces[face]) :] for face in frame.faces}
                frames.append(frame.model_copy(update={"layers": layers, "faces": faces}))
            animation = animation.model_copy(update={"frames": tuple(frames)})
        spec = spec.model_copy(update={"compose": compose, "animation": animation})
        return self._expand_sketches(spec, load)

    def _expand_sketches(self, spec: TextureSpec, load: LoadSprite) -> TextureSpec:
        """The same for the other drawings, whose colors join the shared legend."""
        if spec.compose is None or not sketches(spec):
            return spec
        legend = dict(spec.compose.legend)

        def expand(own: ComposeSpec, size: tuple[int, int] | None) -> ComposeSpec:
            model, canvas = own.model, size or (spec.size, spec.size)
            if isinstance(model, str) and model not in list_models():
                model = self._imported_model(model)
            if model is not None:
                canvas = resolve_model(model, small=True).atlas
            own = own.model_copy(update={"model": model, "legend": dict(legend)})
            own = expand_sprites(own, canvas, load)
            legend.update(own.legend)
            return own

        out = rewrite_sketches(spec, expand)
        compose = spec.compose.model_copy(update={"legend": legend})
        return out.model_copy(update={"compose": compose})

    def _saved_sprite(self, name: str) -> Sprite:
        folder = self._workdir / SPRITES
        path = folder / f"{name}.json"
        if not path.is_file():
            known = ", ".join(sorted(p.stem for p in folder.glob("*.json"))) or "none yet"
            msg = (
                f"no imported sprite named {name!r} ({known}): call import_pixel_art first, or "
                "use a game texture such as 'item/mace'"
            )
            raise SpecError(msg)
        return Sprite.model_validate_json(path.read_text(encoding="utf-8"))

    @staticmethod
    def _vanilla_sprite(texture: str, img: RGBAImage) -> Sprite | None:
        """The texture as text, for blocks and items that are small enough to read."""
        if is_entity_texture(texture) or max(img.shape[:2]) > MAX_VANILLA_DRAWING:
            return None
        return sprite_from_pixels(texture, img)

    def _pin_vanilla(self, spec: TextureSpec) -> TextureSpec:
        """Fix ``vanilla.version`` to the version used, so ``.spec.json`` reproduces it."""
        if spec.mode is not Mode.VANILLA or spec.vanilla is None or spec.vanilla.version:
            return spec
        version = self._vanilla.resolve_version(None)
        return spec.model_copy(
            update={"vanilla": spec.vanilla.model_copy(update={"version": version})}
        )

    def _pin_compose(self, spec: TextureSpec) -> TextureSpec:
        """Fix ``compose.version`` when a material draws from a vanilla texture (SPEC-018)."""
        compose = spec.compose
        if compose is None or compose.version or not vanilla_patterns(compose):
            return spec
        version = self._vanilla.resolve_version(None)
        return spec.model_copy(update={"compose": compose.model_copy(update={"version": version})})

    @staticmethod
    def _sidecar(texture: Path) -> TextureSpec:
        candidates = sidecar_candidates(texture)
        for candidate in candidates:
            if candidate.is_file():
                return TextureSpec.model_validate_json(candidate.read_text(encoding="utf-8"))
        names = " or ".join(path.name for path in candidates)
        msg = f"no spec for {texture}: pass the spec, or keep {names} next to the texture"
        raise SpecError(msg)

    @staticmethod
    def _face_of(texture: Path, paths: dict[Face, Path]) -> Face:
        for face, path in paths.items():
            if path.name == texture.name:
                return face
        expected = ", ".join(path.name for path in paths.values())
        msg = f"{texture.name} is not a texture of this spec: expected one of {expected}"
        raise SpecError(msg)

    @staticmethod
    def _write(
        files: TextureFiles, spec: TextureSpec, ctx: PipelineContext, paths: dict[Face, Path]
    ) -> TextureResult:
        report, preview = _finished(ctx)
        moving = {face: own for face, own in ctx.frames.items() if not is_still(own)}
        for face, path in paths.items():
            meta = mcmeta_file(path)
            if face in moving and ctx.timing is not None:
                save_png(np.concatenate(moving[face]), path)
                data = ctx.timing.to_mcmeta(len(moving[face]))
                _write_text(meta, json.dumps(data, indent=2) + "\n")
            else:
                save_png(ctx.faces[face], path)
                meta.unlink(missing_ok=True)  # left by an animated version, it breaks a still one
        animation_path = None
        if moving and ctx.timing is not None:
            images, durations = gif_frames(
                {str(face): own for face, own in moving.items()},
                ctx.timing,
                tiled=spec.kind is TextureKind.BLOCK,
            )
            save_gif(images, durations, files.gif)
            animation_path = files.gif
        elif ctx.effect is not None:
            save_gif(*film(ctx.effect), files.gif)
            animation_path = files.gif
        else:
            files.gif.unlink(missing_ok=True)
        written = tuple(paths.values())
        written = (*written, *_write_sketches(files, spec, ctx))
        if ctx.emissive is not None:
            save_png(ctx.emissive, files.emissive)
            written = (*written, files.emissive)
        save_png(preview, files.preview)
        model_path = item_model_path = None
        if spec.compose is not None and spec.compose.model is not None:
            texture = files.faces(spec)[Face.ALL].read_bytes()
            model = resolve_model(spec.compose.model)
            project = _painted_project(model, texture)
            if project is None:
                names = GECKOLIB_BONES if spec.armor and spec.armor.layer == "full" else {}
                project = to_bbmodel(model, texture, spec.name, names)
                if model.source is not None:
                    report = _with_issue(report, _source_missing(model.source.path))
            _write_text(files.bbmodel, json.dumps(project, sort_keys=True, indent=2) + "\n")
            model_path = files.bbmodel
            if isinstance(spec.in_hand, HeldModel):
                shown = shown_model(spec)[0] or model
                shape = hold_model(shown, spec.in_hand)
                data = item_model(
                    shown, shape, f"{ANY_MOD}:item/{spec.name}", shelf=spec.rules.shelf
                )
                _write_text(files.item_model, json.dumps(data, indent=2) + "\n")
                item_model_path = files.item_model
        _write_text(files.report, report.to_json() + "\n")
        _write_text(files.spec, spec_json(spec))
        return TextureResult(
            texture_paths=written,
            preview_paths=(files.preview,),
            report=report,
            animation_path=animation_path,
            model_path=model_path,
            item_model_path=item_model_path,
            block_model_paths=files.block_models(spec),
            gui_path=files.gui if spec.gui is not None else None,
        )


def _write_sketches(
    files: TextureFiles, spec: TextureSpec, ctx: PipelineContext
) -> tuple[Path, ...]:
    """The other drawings of the texture and the models of a block with boxes; gives the PNGs."""
    written = []
    for (key, face), path in files.sketches(spec).items():
        save_png(ctx.extras[key][face], path)
        written.append(path)
    if spec.gui is not None:
        _write_text(files.gui, json.dumps(sheet_data(spec.gui), indent=2) + "\n")
    models, particle = block_models(files, spec, ctx)
    for path, data in models.items():
        _write_text(path, json_text(data))
    if particle is not None:
        save_png(particle, files.particle)
        written.append(files.particle)
    return tuple(written)


def _write_text(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        msg = f"cannot write {path}: {exc}. Check that the work dir is writable"
        raise ExportError(msg) from exc
