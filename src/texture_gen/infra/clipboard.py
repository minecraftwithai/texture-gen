"""The image the user copied, and the ones saved a short time ago (SPEC-032).

The clipboard is private: it is only read when asked, the kinds of content are listed first, and
nothing but an image, or the names of copied files, is ever read.
"""

import io
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from shutil import which
from urllib.parse import unquote, urlsplit

from PIL import Image, ImageGrab

from texture_gen.domain.chat import RecentImage

IMAGE_TYPES = ("image/png", "image/webp", "image/jpeg")
"""Kinds of content taken, best first."""
FILES_TYPE = "text/uri-list"
"""What a file manager offers for copied files."""
SUFFIXES = (".png", ".webp", ".jpg", ".jpeg")
MAX_RECENT = 8
MAX_AGE = 24 * 60 * 60
"""Seconds an image counts as recent."""

_TIMEOUT = 5.0
_SCREENSHOTS = ("Screenshots", "Capturas de tela", "Capturas de imagem")
"""Subfolders of the pictures folder where the system saves screenshots."""

type Run = Callable[[Sequence[str], Mapping[str, str]], bytes | None]
"""Runs a program and gives its output, or ``None`` when it fails."""


class ClipboardUnavailableError(Exception):
    """The clipboard cannot be read here; the message says what to install."""


@dataclass(frozen=True)
class Copied:
    """What was copied: the bytes of an image, or an image file."""

    data: bytes | None = None
    file: Path | None = None


def _run(command: Sequence[str], env: Mapping[str, str]) -> bytes | None:
    try:
        done = subprocess.run(
            command, env=dict(env), capture_output=True, timeout=_TIMEOUT, check=False
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    return done.stdout if done.returncode == 0 else None


@dataclass(frozen=True)
class Clipboard:
    """Reads the clipboard of the user's desktop.

    Attributes:
        environ: Environment variables.
        platform: ``sys.platform``.
        run: Runs the programs that read it on Linux.
        find: Finds a program by name.
        runtime: Folder of the session's sockets, when the environment does not tell.
    """

    environ: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    platform: str = sys.platform
    run: Run = _run
    find: Callable[[str], str | None] = which
    runtime: Path | None = None

    def read(self) -> Copied | None:
        """The image that was copied; ``None`` when something else was, or nothing.

        Raises:
            ClipboardUnavailableError: The program that reads it is not installed.
        """
        if self.platform in ("win32", "darwin"):
            return _grabbed(ImageGrab.grabclipboard())
        env = self._screen()
        if "WAYLAND_DISPLAY" in env and (program := self.find("wl-paste")):
            return self._offered(env, [program, "--list-types"], [program, "--no-newline", "-t"])
        if "DISPLAY" in env and (program := self.find("xclip")):
            read = [program, "-selection", "clipboard", "-o", "-t"]
            return self._offered(env, [*read, "TARGETS"], read)
        package = "wl-clipboard" if "WAYLAND_DISPLAY" in env else "xclip"
        msg = f"to take pasted images, install '{package}' (e.g. sudo apt install {package})"
        raise ClipboardUnavailableError(msg)

    def _screen(self) -> dict[str, str]:
        """The environment with the address of the screen.

        The Claude app starts its servers without it, so it is looked up in the usual place.
        """
        env = dict(self.environ)
        if "WAYLAND_DISPLAY" not in env:
            default = self.runtime or Path(f"/run/user/{os.getuid()}")
            folder = Path(env.get("XDG_RUNTIME_DIR") or default)
            sockets = sorted(path for path in folder.glob("wayland-*") if _is_socket(path))
            if sockets:
                env |= {"XDG_RUNTIME_DIR": str(folder), "WAYLAND_DISPLAY": sockets[0].name}
        if "DISPLAY" not in env and (screens := sorted(Path("/tmp/.X11-unix").glob("X*"))):
            env["DISPLAY"] = f":{screens[0].name.removeprefix('X')}"
        return env

    def _offered(
        self, env: Mapping[str, str], listing: Sequence[str], reading: Sequence[str]
    ) -> Copied | None:
        kinds = (self.run(listing, env) or b"").decode("utf-8", "replace").split("\n")
        offered = {kind.strip() for kind in kinds}
        for kind in IMAGE_TYPES:
            if kind in offered and (data := self.run([*reading, kind], env)):
                return Copied(data=data)
        if FILES_TYPE in offered:
            text = (self.run([*reading, FILES_TYPE], env) or b"").decode("utf-8", "replace")
            return _first_image(_local(line.strip()) for line in text.splitlines())
        return None


def _is_socket(path: Path) -> bool:
    try:
        return stat.S_ISSOCK(path.stat().st_mode)
    except OSError:
        return False


def _local(uri: str) -> Path | None:
    parts = urlsplit(uri)
    return Path(unquote(parts.path)) if parts.scheme == "file" else None


def _first_image(paths: Iterable[Path | None]) -> Copied | None:
    for path in paths:
        if path is not None and path.suffix.lower() in SUFFIXES and path.is_file():
            return Copied(file=path)
    return None


def _grabbed(content: Image.Image | list[str] | None) -> Copied | None:
    """What Pillow found on Windows or macOS."""
    if isinstance(content, Image.Image):
        buffer = io.BytesIO()
        content.save(buffer, format="PNG")
        return Copied(data=buffer.getvalue())
    return _first_image([Path(name) for name in content or []])


def image_folders(home: Path) -> list[Path]:
    """Downloads, pictures (and its screenshots) and desktop, by the names of the system."""
    names = {"DOWNLOAD": "Downloads", "PICTURES": "Pictures", "DESKTOP": "Desktop"}
    folders = {key: home / name for key, name in names.items()}
    try:
        text = (home / ".config" / "user-dirs.dirs").read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        text = ""
    for key, name in re.findall(r'^XDG_(\w+)_DIR="([^"]+)"', text, flags=re.MULTILINE):
        if key in folders:
            folders[key] = Path(name.replace("$HOME", str(home)))
    shots = [folders["PICTURES"] / name for name in _SCREENSHOTS]
    listed = [folders["DOWNLOAD"], folders["PICTURES"], *shots, folders["DESKTOP"]]
    return [folder for folder in dict.fromkeys(listed) if folder.is_dir() and folder != home]


def recent_images(folders: Sequence[Path], now: float | None = None) -> list[RecentImage]:
    """Images saved in the last day right inside the folders, newest first; none is opened."""
    now = time.time() if now is None else now
    found: list[tuple[float, Path, int]] = []
    for folder in folders:
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for path in entries:
            if path.suffix.lower() not in SUFFIXES or path.name.startswith("."):
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode) and 0 <= now - info.st_mtime + 60 <= MAX_AGE + 60:
                found.append((info.st_mtime, path, info.st_size))
    found.sort(key=lambda item: (-item[0], item[1]))
    return [
        RecentImage(
            path=path,
            size_kb=(size + 1023) // 1024,
            modified=datetime.fromtimestamp(int(saved), UTC).astimezone(),
        )
        for saved, path, size in found[:MAX_RECENT]
    ]
