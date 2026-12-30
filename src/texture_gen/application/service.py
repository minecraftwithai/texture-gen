"""``TextureService``: the facade every adapter calls (CLI and MCP behave the same)."""

import json
import os
import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import ValidationError

from texture_gen.application.layout import (
    TextureFiles,
    mcmeta_file,
    sidecar_candidates,
    spec_json,
)
from texture_gen.application.ports import Exporter
from texture_gen.core.animation import is_still
from texture_gen.core.color.presets import get_preset, list_presets
from texture_gen.core.compose import vanilla_patterns
from texture_gen.core.model import list_models, model_info, resolve_model, to_bbmodel
from texture_gen.core.patch import apply_patch
from texture_gen.core.preprocess import list_removers, prepare_reference, register_remover
from texture_gen.core.preview import block_sheet, entity_sheet, gif_frames, item_sheet
from texture_gen.core.reference import analysis_sheet, cluster_colors
from texture_gen.core.sprite import (
    expand_sprites,
    import_sheet,
    read_drawings,
    sprite_from_pixels,
)
from texture_gen.core.validation import ValidationContext, validate
from texture_gen.core.vanilla import color_counts
from texture_gen.domain.animation import Animation, frame_compose
from texture_gen.domain.catalog import PaletteInfo
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.export import ExportResult
from texture_gen.domain.model import ModelInfo
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.reference import ReferenceAnalysis, ReferenceColor
from texture_gen.domain.report import Report, TextureResult
from texture_gen.domain.spec import ExportSpec, ReferenceSpec, TextureSpec
from texture_gen.domain.sprite import MAX_SPRITE_SIDE, Sprite, SpriteImport
from texture_gen.domain.types import Face, Mode, RGBAImage, TextureKind
from texture_gen.domain.vanilla import (
    ENTITY_PREFIX,
    VanillaDownload,
    VanillaTextureInfo,
    VanillaTextureList,
)
from texture_gen.errors import ExportError, GenerationError, SpecError
from texture_gen.infra.image_io import load_image, save_gif, save_png
from texture_gen.infra.rembg_remover import RembgRemover
from texture_gen.infra.vanilla import VanillaLibrary
from texture_gen.pipeline import (
    PipelineContext,
    build_pipeline,
    build_review_pipeline,
    resolve_spec,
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
REFERENCE_PREVIEWS = "_reference"
"""Subfolder of the work dir with the reference analysis sheets (SPEC-019)."""


def register_rembg() -> None:
    """Register the rembg background remover (``reference.background='rembg'``).

    Without the ``bg`` extra, using it fails with an install hint. Safe to call more than once.
    """
    if "rembg" not in list_removers():
        register_remover("rembg")(RembgRemover)


register_rembg()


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
    ) -> None:
        """Create the service.

        Args:
            workdir: Folder that receives one subfolder per texture.
            exporter: Writes into a mod's assets (SPEC-010); without it ``export`` fails.
            vanilla: The user's Minecraft textures; by default found from the environment.
        """
        self._workdir = Path(workdir)
        self._exporter = exporter
        self._vanilla = vanilla or VanillaLibrary.from_env(os.environ)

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
        resolved = resolve_spec(self._pin_compose(self._pin_vanilla(self._expand(spec))))
        return self._make(resolved, TextureFiles(self._workdir / resolved.name, resolved.name))

    def _make(self, resolved: TextureSpec, files: TextureFiles) -> TextureResult:
        pipeline = build_pipeline(
            resolved,
            load_image=load_image,
            load_vanilla=self._vanilla.read_texture,
            load_animation=self._vanilla.read_animation,
        )
        ctx = pipeline.run(start_context(resolved))
        return self._write(files, resolved, ctx, files.faces(resolved))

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
        if resolved.animation is not None:
            apply_patch(np.zeros((resolved.size, resolved.size, 4), dtype=np.uint8), edits)
            return self._make(resolved, files)
        faces[face] = apply_patch(faces[face], edits)
        start = replace(start_context(resolved), faces=faces)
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

    def models(self) -> list[ModelInfo]:
        """The entity models a compose spec can paint (SPEC-020), with their face rectangles."""
        return [model_info(name) for name in list_models()]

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

    def export(self, result: TextureResult, export: ExportSpec) -> ExportResult:
        """Write a generated texture into a mod's assets.

        Raises:
            ExportError: No exporter is configured, or the export failed.
        """
        if self._exporter is None:
            msg = (
                "Minecraft export is not available yet (SPEC-010): copy the PNGs from "
                f"{self._workdir} into assets/{export.modid}/textures/ by hand"
            )
            raise ExportError(msg)
        return self._exporter.export(result, export)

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
        kind: Literal["block", "item", "entity"] | None = None,
        version: str | None = None,
    ) -> VanillaTextureList:
        """Vanilla texture names of the user's Minecraft, filtered by substring and kind.

        Raises:
            VanillaError: The game (or that version) is not available.
        """
        resolved = self._vanilla.resolve_version(version)
        names = self._vanilla.list_textures(resolved, contains, kind)
        return VanillaTextureList(version=resolved, textures=tuple(names))

    def vanilla_texture(self, texture: str, version: str | None = None) -> VanillaTextureInfo:
        """A vanilla texture's colors (most used first) and a preview sheet of it.

        The sheet is written to ``<workdir>/_vanilla/``.

        Raises:
            VanillaError: The game, the version or the texture is not available.
        """
        resolved = self._vanilla.resolve_version(version)
        img = self._vanilla.read_texture(texture, resolved)
        strip = self._vanilla.read_animation(texture, resolved)
        if texture.startswith(ENTITY_PREFIX):
            sheet = entity_sheet(img)
        elif texture.startswith("item/"):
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

    def _expand(self, spec: TextureSpec) -> TextureSpec:
        """Replace the ``sprite`` layers by grids: the saved spec stands on its own (SPEC-025)."""
        if spec.compose is None:
            return spec
        version = spec.compose.version

        def load(name: str) -> Sprite:
            if "/" not in name:
                return self._saved_sprite(name)
            return sprite_from_pixels(name, self._vanilla.read_texture(name, version))

        compose = expand_sprites(spec.compose, spec.size, load)
        animation = spec.animation
        if isinstance(animation, Animation):
            frames = []
            for frame in animation.frames:  # each one may add colors to the shared legend
                own = expand_sprites(
                    frame_compose(compose, frame.model_copy(update={"replace": False})),
                    spec.size,
                    load,
                )
                compose = compose.model_copy(update={"legend": own.legend})
                layers = own.layers[len(compose.layers) :]
                faces = {face: own.faces[face][len(compose.faces[face]) :] for face in frame.faces}
                frames.append(frame.model_copy(update={"layers": layers, "faces": faces}))
            animation = animation.model_copy(update={"frames": tuple(frames)})
        return spec.model_copy(update={"compose": compose, "animation": animation})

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
        if texture.startswith(ENTITY_PREFIX) or max(img.shape[:2]) > MAX_VANILLA_DRAWING:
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
        else:
            files.gif.unlink(missing_ok=True)
        written = tuple(paths.values())
        if ctx.emissive is not None:
            save_png(ctx.emissive, files.emissive)
            written = (*written, files.emissive)
        save_png(preview, files.preview)
        _write_text(files.report, report.to_json() + "\n")
        _write_text(files.spec, spec_json(spec))
        model_path = None
        if spec.compose is not None and spec.compose.model is not None:
            texture = files.faces(spec)[Face.ALL].read_bytes()
            project = to_bbmodel(resolve_model(spec.compose.model), texture, spec.name)
            _write_text(files.bbmodel, json.dumps(project, sort_keys=True, indent=2) + "\n")
            model_path = files.bbmodel
        return TextureResult(
            texture_paths=written,
            preview_paths=(files.preview,),
            report=report,
            animation_path=animation_path,
            model_path=model_path,
        )


def _write_text(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        msg = f"cannot write {path}: {exc}. Check that the work dir is writable"
        raise ExportError(msg) from exc
