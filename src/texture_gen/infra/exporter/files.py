"""Files to write in a mod: everything is worked out first, then written all or nothing."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from texture_gen.errors import ExportError

RESOURCES = Path("src/main/resources")
"""Where a Fabric or NeoForge project keeps its ``assets/``."""


@dataclass(frozen=True)
class PlannedFile:
    """A file the export wants to write.

    Attributes:
        path: Where.
        content: Its bytes.
        merged: It has what was there plus the new entry, so replacing it loses nothing.
        replaces: A JSON written there by an earlier export, which this one takes over.
    """

    path: Path
    content: bytes
    merged: bool = False
    replaces: Any = None

    def is_done(self) -> bool:
        """Whether the file already has this content (JSON written another way counts)."""
        if not self.path.is_file():
            return False
        if self.path.read_bytes() == self.content:
            return True
        return self.path.suffix == ".json" and read_json(self.path) == json.loads(self.content)

    def may_replace(self) -> bool:
        """Whether nothing of the user is lost by replacing the file that is there."""
        return self.merged or (self.replaces is not None and read_json(self.path) == self.replaces)


def json_bytes(data: Any, indent: str | int = 2) -> bytes:
    """JSON as the game's own files: indented, UTF-8, with a final newline."""
    return (json.dumps(data, indent=indent, ensure_ascii=False) + "\n").encode("utf-8")


def read_json(path: Path) -> Any:
    """The content of a JSON file, or ``None`` when it is missing or broken."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError, UnicodeDecodeError, json.JSONDecodeError:
        return None


def resources_folder(root: Path, modid: str) -> Path:
    """The folder that holds ``assets/``, from any folder of the mod the user is likely to give.

    Raises:
        ExportError: The folder does not exist.
    """
    if not root.is_dir():
        msg = f"folder not found: {root}. Pass the mod's resources folder, e.g. {RESOURCES}"
        raise ExportError(msg)
    if (root / RESOURCES).is_dir():
        return root / RESOURCES
    if root.name == "assets":
        return root.parent
    if root.name == modid and root.parent.name == "assets":
        return root.parent.parent
    return root


def write_all(files: Iterable[PlannedFile]) -> None:
    """Write every file; if one fails, put back what was there before.

    Raises:
        ExportError: A file cannot be written.
    """
    before: list[tuple[Path, bytes | None]] = []
    folders: list[Path] = []
    try:
        for file in files:
            missing = [p for p in file.path.parents if not p.exists()]
            file.path.parent.mkdir(parents=True, exist_ok=True)
            folders += missing
            before.append((file.path, file.path.read_bytes() if file.path.exists() else None))
            file.path.write_bytes(file.content)
    except OSError as exc:
        _undo(before, folders)
        msg = f"cannot write in the mod: {exc}. Nothing was changed"
        raise ExportError(msg) from exc


def _undo(before: list[tuple[Path, bytes | None]], folders: list[Path]) -> None:
    for path, content in reversed(before):
        if content is not None:
            path.write_bytes(content)
        elif path.is_file():
            path.unlink()
    for folder in sorted(folders, key=lambda p: -len(p.parts)):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
