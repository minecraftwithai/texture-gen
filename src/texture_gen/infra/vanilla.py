"""The user's Minecraft install: find client jars, read vanilla textures, download the client.

Textures belong to Mojang and are only read from the user's own game (or the official client
jar downloaded from Mojang on request): nothing is shipped with texture-gen.
"""

import difflib
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import numpy as np
from PIL import Image, UnidentifiedImageError

from texture_gen.domain.animation import Strip, Timing
from texture_gen.domain.font import FontSource, LetterSheet
from texture_gen.domain.types import RGBAImage
from texture_gen.domain.vanilla import VanillaDownload, is_entity_texture
from texture_gen.errors import VanillaError

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
"""Official list of Minecraft versions (used when the launcher has no json for a version)."""
TRUSTED_DOMAIN = "mojang.com"
ENV_MINECRAFT_DIR = "TEXGEN_MINECRAFT_DIR"
ENV_CACHE_DIR = "TEXGEN_CACHE_DIR"
TEXTURES_PREFIX = "assets/minecraft/textures/"
DOWNLOAD_HINT = (
    "open that version once in the Minecraft launcher, or call download_minecraft (it downloads "
    "the official client from Mojang; ask the user first)"
)
_TIMEOUT_SECONDS = 120
_MAX_SUGGESTIONS = 5

type Fetch = Callable[[str], bytes]
"""Downloads a URL (injectable, so tests never touch the network)."""


def fetch_url(url: str) -> bytes:
    """Download ``url`` over HTTPS.

    Raises:
        VanillaError: If the download fails.
    """
    try:
        with urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as response:
            data: bytes = response.read()
    except OSError as exc:
        msg = f"cannot download {url}: {exc}. Check the internet connection and try again"
        raise VanillaError(msg) from exc
    return data


@dataclass(frozen=True)
class InstalledVersion:
    """A Minecraft version whose client jar is on disk.

    Attributes:
        id: Version id, e.g. ``'1.21.4'``.
        type: ``'release'``, ``'snapshot'``, ...
        release_time: ISO time from the version json (sorts chronologically).
        jar: The client jar.
    """

    id: str
    type: str
    release_time: str
    jar: Path


def _default_dirs(environ: Mapping[str, str], platform: str, home: Path) -> tuple[Path, Path]:
    if platform == "win32":
        roaming = Path(environ.get("APPDATA") or home / "AppData" / "Roaming")
        local = Path(environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
        return roaming / ".minecraft", local / "texture-gen"
    cache = Path(environ.get("XDG_CACHE_HOME") or home / ".cache") / "texture-gen"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "minecraft", cache
    return home / ".minecraft", cache


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    trusted = host == TRUSTED_DOMAIN or host.endswith("." + TRUSTED_DOMAIN)
    if parsed.scheme != "https" or not trusted:
        msg = f"refusing to download {url}: only HTTPS URLs on *.{TRUSTED_DOMAIN} are trusted"
        raise VanillaError(msg)


def _read_json(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _strip(img: RGBAImage, section: dict[str, Any]) -> Strip | None:
    """The frames of an image, cut as the game does; ``None`` when there is only one."""
    height, width = img.shape[:2]
    side = min(height, width)
    frame_height, frame_width = int(section.get("height", side)), int(section.get("width", side))
    frames = tuple(
        img[y : y + frame_height, x : x + frame_width].copy()
        for y in range(0, height - frame_height + 1, frame_height)
        for x in range(0, width - frame_width + 1, frame_width)
    )
    if len(frames) < 2:  # noqa: PLR2004
        return None
    return Strip(frames, Timing.from_mcmeta(section, len(frames)))


_LETTER_HEIGHT = 8
VanillaKind = Literal["block", "item", "entity", "particle", "gui"]


def _is_kind(name: str, kind: str) -> bool:
    return is_entity_texture(name) if kind == "entity" else name.startswith(f"{kind}/")


def _read_font(
    jar: zipfile.ZipFile, name: str, sheets: list[LetterSheet], spaces: dict[str, float]
) -> None:
    """Add what a font file has, and the ones it refers to, in order."""
    font = json.loads(jar.read(f"assets/minecraft/font/{name.removeprefix('minecraft:')}.json"))
    for provider in font["providers"]:
        match provider["type"]:
            case "reference":
                _read_font(jar, provider["id"], sheets, spaces)
            case "space":
                spaces.update(provider["advances"])
            case "bitmap":
                file = provider["file"].removeprefix("minecraft:")
                with Image.open(io.BytesIO(jar.read(f"{TEXTURES_PREFIX}{file}"))) as opened:
                    image = np.array(opened.convert("RGBA"), dtype=np.uint8)
                chars = tuple(provider["chars"])
                height = provider.get("height", _LETTER_HEIGHT)
                sheets.append(LetterSheet(image, chars, height, provider["ascent"]))
            case _:  # Unifont: letters the other sheets do not have
                pass


class VanillaLibrary:
    """Vanilla textures from the client jars of the user's Minecraft (and of the local cache)."""

    def __init__(self, minecraft_dir: Path, cache_dir: Path, fetch: Fetch = fetch_url) -> None:
        """Create the library.

        Args:
            minecraft_dir: The game folder (``.minecraft``), with ``versions/<id>/<id>.jar``.
            cache_dir: Where downloaded clients go (same ``versions/`` layout).
            fetch: Downloads a URL.
        """
        self.minecraft_dir = Path(minecraft_dir)
        self.cache_dir = Path(cache_dir)
        self._fetch = fetch

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str],
        platform: str = sys.platform,
        home: Path | None = None,
    ) -> VanillaLibrary:
        """The library for this machine: ``TEXGEN_MINECRAFT_DIR``/``TEXGEN_CACHE_DIR`` or defaults.

        Defaults: Windows ``%APPDATA%/.minecraft`` and ``%LOCALAPPDATA%/texture-gen``; macOS
        ``~/Library/Application Support/minecraft``; Linux ``~/.minecraft``; cache elsewhere in
        ``$XDG_CACHE_HOME`` (or ``~/.cache``) ``/texture-gen``.
        """
        minecraft, cache = _default_dirs(environ, platform, home or Path.home())
        return cls(
            Path(environ.get(ENV_MINECRAFT_DIR) or minecraft),
            Path(environ.get(ENV_CACHE_DIR) or cache),
        )

    # ------------------------------------------------------------------ versions

    def _roots(self) -> tuple[Path, Path]:
        return self.minecraft_dir / "versions", self.cache_dir / "versions"

    def versions(self) -> list[InstalledVersion]:
        """Versions with a client jar, newest first (game folder first on duplicates)."""
        found: dict[str, InstalledVersion] = {}
        for root in self._roots():
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                jar, meta = folder / f"{folder.name}.jar", folder / f"{folder.name}.json"
                if folder.name in found or not jar.is_file():
                    continue
                info = _read_json(meta) if meta.is_file() else {}
                found[folder.name] = InstalledVersion(
                    id=folder.name,
                    type=str(info.get("type", "unknown")),
                    release_time=str(info.get("releaseTime", "")),
                    jar=jar,
                )
        return sorted(found.values(), key=lambda v: (v.release_time, v.id), reverse=True)

    def resolve_version(self, version: str | None) -> str:
        """The version to read: ``version`` if available, else the newest installed release.

        Raises:
            VanillaError: Nothing installed, or ``version`` is not available.
        """
        return self._installed(version).id

    def _installed(self, version: str | None) -> InstalledVersion:
        available = self.versions()
        if version is not None:
            for item in available:
                if item.id == version:
                    return item
            names = ", ".join(v.id for v in available) or "none"
            msg = (
                f"Minecraft {version} is not available (available: {names}): "
                f"{DOWNLOAD_HINT} with version='{version}'"
            )
            raise VanillaError(msg)
        if not available:
            msg = (
                f"no Minecraft client jar found in {self.minecraft_dir} or {self.cache_dir}: "
                f"{DOWNLOAD_HINT}"
            )
            raise VanillaError(msg)
        releases = [v for v in available if v.type == "release"]
        return (releases or available)[0]

    # ------------------------------------------------------------------ textures

    def list_textures(
        self,
        version: str | None = None,
        contains: str = "",
        kind: VanillaKind | None = None,
    ) -> list[str]:
        """Texture names (``block/stone``) of a version, filtered by substring and kind, sorted."""
        with zipfile.ZipFile(self._installed(version).jar) as jar:
            names = [
                entry[len(TEXTURES_PREFIX) : -len(".png")]
                for entry in jar.namelist()
                if entry.startswith(TEXTURES_PREFIX) and entry.endswith(".png")
            ]
        return sorted(
            name for name in names if contains in name and (kind is None or _is_kind(name, kind))
        )

    def read_texture(self, texture: str, version: str | None = None) -> RGBAImage:
        """Read a vanilla texture as RGBA (first frame of animated textures).

        Args:
            texture: Name like ``block/diamond_ore``.
            version: Minecraft version; null for the newest installed release.

        Raises:
            VanillaError: Missing version or texture (with similar names), or unreadable PNG.
        """
        img, strip = self._read(texture, version)
        return img if strip is None else strip.frames[0]

    def read_animation(self, texture: str, version: str | None = None) -> Strip | None:
        """The frames and timing of a texture the game animates; ``None`` for a still one.

        Args:
            texture: Name like ``block/lava_still``.
            version: Minecraft version; null for the newest installed release.

        Raises:
            VanillaError: Same as :meth:`read_texture`.
        """
        return self._read(texture, version)[1]

    def _read(self, texture: str, version: str | None) -> tuple[RGBAImage, Strip | None]:
        """The whole image of a texture and, if the game animates it, its frames.

        Args:
            texture: Name like ``block/diamond_ore``.
            version: Minecraft version; null for the newest installed release.

        Raises:
            VanillaError: Missing version or texture (with similar names), or unreadable PNG.
        """
        installed = self._installed(version)
        entry = f"{TEXTURES_PREFIX}{texture}.png"
        with zipfile.ZipFile(installed.jar) as jar:
            try:
                data = jar.read(entry)
            except KeyError:
                names = [
                    e[len(TEXTURES_PREFIX) : -len(".png")]
                    for e in jar.namelist()
                    if e.startswith(TEXTURES_PREFIX) and e.endswith(".png")
                ]
                close = difflib.get_close_matches(texture, names, n=_MAX_SUGGESTIONS)
                similar = f"; similar: {', '.join(close)}" if close else ""
                msg = (
                    f"vanilla texture {texture!r} not found in Minecraft {installed.id}{similar}. "
                    "Search with list_vanilla_textures"
                )
                raise VanillaError(msg) from None
            meta = f"{entry}.mcmeta"
            section = None
            if meta in jar.namelist():
                section = json.loads(jar.read(meta)).get("animation")
        try:
            with Image.open(io.BytesIO(data)) as opened:
                rgba = np.array(opened.convert("RGBA"), dtype=np.uint8)
        except (UnidentifiedImageError, OSError) as exc:
            msg = f"vanilla texture {texture!r} of Minecraft {installed.id} cannot be decoded"
            raise VanillaError(msg) from exc
        return rgba, None if section is None else _strip(rgba, section)

    def read_font(self, version: str | None = None) -> FontSource:
        """The letters the game writes with (its default font, without the ones of Unifont).

        Args:
            version: Minecraft version; null for the newest installed release.

        Raises:
            VanillaError: Missing version, or a font that cannot be read.
        """
        installed = self._installed(version)
        sheets: list[LetterSheet] = []
        spaces: dict[str, float] = {}
        try:
            with zipfile.ZipFile(installed.jar) as jar:
                _read_font(jar, "minecraft:default", sheets, spaces)
        except (KeyError, ValueError, OSError) as exc:
            msg = f"the font of Minecraft {installed.id} cannot be read: {exc}"
            raise VanillaError(msg) from exc
        return FontSource(tuple(sheets), spaces)

    # ------------------------------------------------------------------ download

    def _version_meta(self, version: str | None) -> dict[str, Any]:
        if version is not None:
            for root in self._roots():
                local = root / version / f"{version}.json"
                if local.is_file():
                    return _read_json(local)
        manifest = json.loads(self._get(MANIFEST_URL))
        wanted = version or manifest["latest"]["release"]
        for entry in manifest["versions"]:
            if entry["id"] == wanted:
                meta: dict[str, Any] = json.loads(self._get(entry["url"]))
                return meta
        msg = f"Minecraft {wanted} does not exist in the official version list; check the version"
        raise VanillaError(msg)

    def _get(self, url: str) -> bytes:
        _check_url(url)
        return self._fetch(url)

    def download(self, version: str | None = None) -> VanillaDownload:
        """Make the official client jar of ``version`` available locally (cache).

        Does nothing when the jar is already on disk. Otherwise downloads it from Mojang, checks
        its SHA-1 and writes it with its version json under ``cache_dir/versions/<id>/``.

        Args:
            version: Minecraft version; null for the latest release.

        Returns:
            Where the jar is.

        Raises:
            VanillaError: Unknown version, untrusted URL, failed download or wrong SHA-1.
        """
        if version is not None:
            for item in self.versions():
                if item.id == version:
                    return VanillaDownload(
                        version=item.id, path=item.jar, size=item.jar.stat().st_size
                    )
        meta = self._version_meta(version)
        version_id = str(meta["id"])
        client = meta["downloads"]["client"]
        data = self._get(str(client["url"]))
        digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()
        if digest != client["sha1"]:
            msg = (
                f"the downloaded Minecraft {version_id} client has the wrong SHA-1 ({digest}, "
                f"expected {client['sha1']}): nothing was saved; try again"
            )
            raise VanillaError(msg)
        folder = self.cache_dir / "versions" / version_id
        folder.mkdir(parents=True, exist_ok=True)
        jar = folder / f"{version_id}.jar"
        partial = jar.with_suffix(".jar.part")
        partial.write_bytes(data)
        partial.replace(jar)
        (folder / f"{version_id}.json").write_text(json.dumps(meta), encoding="utf-8")
        return VanillaDownload(version=version_id, path=jar, size=len(data))
