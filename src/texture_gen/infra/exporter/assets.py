"""The export itself: plan every file, check it, then write."""

import json
import re
from pathlib import Path
from typing import Any

from texture_gen.domain.export import ExportResult
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import ExportSpec
from texture_gen.errors import ExportError
from texture_gen.infra.exporter.files import (
    PlannedFile,
    json_bytes,
    resources_folder,
    write_all,
)
from texture_gen.infra.exporter.registry import kind_exporter

SCREENS = "gui_screens"
"""Folder of the places of a screen's elements, in the mod's assets."""
LANG = "en_us"
"""The language the game falls back to."""


def _readable(name: str) -> str:
    """``cyan_ore`` → ``Cyan Ore``."""
    return " ".join(word.capitalize() for word in name.split("_"))


def _named(path: Path, key: str, name: str | None, default: str) -> PlannedFile | None:
    """The language file with one more name; ``None`` when it already has it.

    A name that is there stays, unless another one was asked for.

    Raises:
        ExportError: The file is not valid JSON.
    """
    if not path.is_file():
        return PlannedFile(path, json_bytes({key: name or default}), merged=True)
    text = path.read_text(encoding="utf-8-sig")
    try:
        entries = json.loads(text)
        if not isinstance(entries, dict):
            raise TypeError
    except (json.JSONDecodeError, TypeError) as exc:
        msg = f"{path} is not a valid language file ({exc or 'not an object'}): fix it first"
        raise ExportError(msg) from exc
    if key in entries and name in (None, entries[key]):
        return None
    own = re.search(r"\n([ \t]+)\"", text)
    content = json_bytes({**entries, key: name or default}, own[1] if own else 2)
    return PlannedFile(path, content, merged=True)


class AssetsExporter:
    """Writes textures, models, definitions and names under ``assets/<modid>/``."""

    def export(self, result: TextureResult, export: ExportSpec) -> ExportResult:
        """Write a generated texture into a mod.

        Files that exist and are different stay, unless ``overwrite``; the language file only gets
        a new line. Nothing is written when something is wrong.

        Args:
            result: The texture; its report has the spec.
            export: Mod id, resources folder and options.

        Returns:
            The files created, updated, already right and left alone, and notes.

        Raises:
            ExportError: The folder does not exist, a language file is broken, the options do not
                fit the block, or a file cannot be written.
        """
        spec = result.report.spec
        if spec is None:
            msg = "this texture has no spec: generate it again before exporting"
            raise ExportError(msg)
        resources = resources_folder(Path(export.root), export.modid)
        assets = resources / "assets" / export.modid
        kind = kind_exporter(result, spec, export, assets)
        planned = kind.plan()
        if kind.lang_key is not None:
            path = assets / "lang" / f"{LANG}.json"
            named = _named(path, kind.lang_key, export.display_name, _readable(spec.name))
            planned += [] if named is None else [named]
        return _written(planned, list(kind.notes), resources, export)

    def export_screen(self, name: str, data: Any, export: ExportSpec) -> ExportResult:
        """Write where the elements of a screen are, ``gui_screens/<name>.json`` (SPEC-042).

        Raises:
            ExportError: The folder does not exist or the file cannot be written.
        """
        resources = resources_folder(Path(export.root), export.modid)
        path = resources / "assets" / export.modid / SCREENS / f"{name}.json"
        note = (
            f"the game ignores {SCREENS}/{name}.json: it says where each element is, for the code "
            "(or a library) that opens the screen. Export its gui textures and icons too"
        )
        return _written([PlannedFile(path, json_bytes(data))], [note], resources, export)


def _written(
    planned: list[PlannedFile], notes: list[str], resources: Path, export: ExportSpec
) -> ExportResult:
    """Write what is new or may be replaced, and say what was done with each file."""
    assets = resources / "assets" / export.modid
    others = sorted(p.name for p in resources.glob("assets/*") if p.is_dir())
    if others and not assets.is_dir() and others != ["minecraft"]:
        known = ", ".join(others)
        notes.insert(0, f"the mod had no assets for {export.modid!r}, only {known}: right id?")

    done = [file for file in planned if file.is_done()]
    new = [file for file in planned if not file.path.exists()]
    changed = [file for file in planned if file not in done and file not in new]
    updated = [file for file in changed if export.overwrite or file.may_replace()]
    skipped = [file for file in changed if file not in updated]
    if skipped:
        notes.insert(0, "some files are different from the ones there: overwrite=true replaces")
    if not export.dry_run:
        write_all([*new, *updated])
    return ExportResult(
        root=resources,
        created=tuple(file.path for file in new),
        updated=tuple(file.path for file in updated),
        skipped=tuple(file.path for file in skipped),
        unchanged=tuple(file.path for file in done),
        notes=tuple(notes),
    )
