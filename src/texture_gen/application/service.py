"""``TextureService``: the facade every adapter calls (CLI and MCP behave the same)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from texture_gen.application.layout import TextureFiles, sidecar_candidates, spec_json
from texture_gen.application.ports import Exporter
from texture_gen.core.color.presets import get_preset, list_presets
from texture_gen.core.generators import list_generators
from texture_gen.core.patch import apply_patch
from texture_gen.core.preprocess import list_removers, register_remover
from texture_gen.core.validation import ValidationContext, validate
from texture_gen.domain.catalog import GeneratorInfo, PaletteInfo
from texture_gen.domain.export import ExportResult
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.report import Report, TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.types import Face, RGBAImage, TextureKind
from texture_gen.errors import ExportError, GenerationError, SpecError
from texture_gen.infra.image_io import load_image, save_png
from texture_gen.infra.rembg_remover import RembgRemover
from texture_gen.pipeline import (
    PipelineContext,
    build_pipeline,
    build_review_pipeline,
    resolve_spec,
    start_context,
)

DEFAULT_WORKDIR = Path("out")
"""Work dir used when none is given: ``./out/<name>/``."""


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

    def __init__(self, workdir: Path = DEFAULT_WORKDIR, exporter: Exporter | None = None) -> None:
        """Create the service.

        Args:
            workdir: Folder that receives one subfolder per texture.
            exporter: Writes into a mod's assets (SPEC-010); without it ``export`` fails.
        """
        self._workdir = Path(workdir)
        self._exporter = exporter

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
        resolved = resolve_spec(spec)
        ctx = build_pipeline(resolved, load_image=load_image).run(start_context(resolved))
        files = TextureFiles(self._workdir / resolved.name, resolved.name)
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
            size: Texture size: 16, 32 or 64.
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
        faces[face] = apply_patch(faces[face], edits)
        start = replace(start_context(resolved), faces=faces)
        ctx = build_review_pipeline(resolved, load_image=load_image).run(start)
        return self._write(files, resolved, ctx, paths)

    def validate(self, texture: Path, kind: TextureKind) -> Report:
        """Measure a PNG and run the validation rules (no palette, nothing written).

        Args:
            texture: The PNG to check.
            kind: Item or block: decides which rules apply.

        Returns:
            The report (``spec`` is null).

        Raises:
            SpecError: The file does not exist.
            ReferenceImageError: The file is not a readable image.
        """
        return validate(_read_texture(Path(texture)), ValidationContext(kind=kind))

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

    def generators(self) -> list[GeneratorInfo]:
        """The procedural generators, with parameter schemas and examples, sorted by name."""
        return list_generators()

    def palettes(self) -> list[PaletteInfo]:
        """The palette presets, sorted by name."""
        return [PaletteInfo(name=name, ramps=get_preset(name).ramps) for name in list_presets()]

    # ------------------------------------------------------------------ helpers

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
        for face, path in paths.items():
            save_png(ctx.faces[face], path)
        save_png(preview, files.preview)
        _write_text(files.report, report.to_json() + "\n")
        _write_text(files.spec, spec_json(spec))
        return TextureResult(
            texture_paths=tuple(paths.values()), preview_paths=(files.preview,), report=report
        )


def _write_text(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        msg = f"cannot write {path}: {exc}. Check that the work dir is writable"
        raise ExportError(msg) from exc
