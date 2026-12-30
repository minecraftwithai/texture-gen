"""``VanillaLibrary``: finds the game, reads textures, downloads the client (CA1-CA3)."""

import json
from pathlib import Path

import numpy as np
import pytest

from helpers.vanilla import fake_ore, fake_stone, install, jar_bytes, sha1, version_json
from texture_gen.errors import ReferenceImageError, VanillaError
from texture_gen.infra.vanilla import MANIFEST_URL, VanillaLibrary


class FakeWeb:
    def __init__(self, pages: dict[str, bytes]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        return self.pages[url]


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / ".minecraft", tmp_path / "cache"


def _library(dirs: tuple[Path, Path], web: FakeWeb | None = None) -> VanillaLibrary:
    return VanillaLibrary(dirs[0], dirs[1], fetch=web or FakeWeb({}))


# --------------------------------------------------------------------------- CA1


def test_reads_a_texture(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00")
    img = _library(dirs).read_texture("block/diamond_ore")
    assert img.dtype == np.uint8
    assert np.array_equal(img, fake_ore())


def test_a_tall_texture_is_not_an_animation(tmp_path: Path) -> None:
    witch = np.zeros((128, 64, 4), dtype=np.uint8)
    witch[100:, :] = 255
    install(tmp_path, "1.21.4", "2024", data=jar_bytes({"entity/witch/witch": witch}))
    library = VanillaLibrary(tmp_path, tmp_path / "cache")
    np.testing.assert_array_equal(library.read_texture("entity/witch/witch"), witch)
    assert library.read_animation("entity/witch/witch") is None


def test_animated_textures_give_the_first_frame(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00")
    assert np.array_equal(_library(dirs).read_texture("block/sea_lantern"), fake_stone())


def test_lists_textures(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00")
    library = _library(dirs)
    assert library.list_textures() == [
        "block/diamond_ore",
        "block/red_stained_glass",
        "block/sea_lantern",
        "block/stone",
        "entity/test_mob/test_mob",
        "item/diamond_sword",
    ]
    assert library.list_textures(contains="diamond", kind="block") == ["block/diamond_ore"]
    assert library.list_textures(kind="entity") == ["entity/test_mob/test_mob"]


def test_missing_texture_suggests_names(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00")
    with pytest.raises(VanillaError, match=r"block/diamond_or3.*block/diamond_ore"):
        _library(dirs).read_texture("block/diamond_or3")


def test_missing_version_says_how_to_download(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00")
    with pytest.raises(VanillaError, match=r"2\.0.*available: 1\.0.*download_minecraft"):
        _library(dirs).read_texture("block/stone", "2.0")


def test_no_game_at_all(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00", jar=False)
    with pytest.raises(VanillaError, match="download_minecraft"):
        _library(dirs).resolve_version(None)


def test_vanilla_error_is_a_reference_error() -> None:
    assert issubclass(VanillaError, ReferenceImageError)


# --------------------------------------------------------------------------- CA2


def test_latest_release_with_a_jar_wins(dirs: tuple[Path, Path]) -> None:
    mc, cache = dirs
    install(mc, "1.0", "2020-01-01T00:00:00+00:00")
    install(mc, "3.0", "2023-01-01T00:00:00+00:00", jar=False)
    install(mc, "2.1-snapshot", "2024-01-01T00:00:00+00:00", kind="snapshot")
    install(cache, "2.0", "2022-01-01T00:00:00+00:00")
    library = _library(dirs)
    assert library.resolve_version(None) == "2.0"
    assert [v.id for v in library.versions()] == ["2.1-snapshot", "2.0", "1.0"]
    assert library.resolve_version("2.1-snapshot") == "2.1-snapshot"


def test_snapshots_only(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "9w9a", "2020-01-01T00:00:00+00:00", kind="snapshot")
    assert _library(dirs).resolve_version(None) == "9w9a"


# --------------------------------------------------------------------------- CA3


def test_download_uses_the_launcher_json(dirs: tuple[Path, Path]) -> None:
    mc, cache = dirs
    data = install(mc, "1.0", "2020-01-01T00:00:00+00:00", jar=False)
    url = version_json("1.0", "x", "release", data)["downloads"]["client"]["url"]  # type: ignore[index]
    web = FakeWeb({url: data})
    result = _library(dirs, web).download("1.0")
    assert web.calls == [url]
    assert result.version == "1.0"
    assert result.path == cache / "versions" / "1.0" / "1.0.jar"
    assert result.path.read_bytes() == data
    assert result.size == len(data)
    assert _library(dirs).resolve_version(None) == "1.0"


def test_download_without_launcher_uses_the_manifest(dirs: tuple[Path, Path]) -> None:
    data = jar_bytes()
    meta = version_json("2.0", "2022-01-01T00:00:00+00:00", "release", data)
    meta_url = "https://piston-meta.mojang.com/v1/packages/abc/2.0.json"
    manifest = {
        "latest": {"release": "2.0", "snapshot": "2.1"},
        "versions": [{"id": "2.0", "type": "release", "url": meta_url}],
    }
    client_url = meta["downloads"]["client"]["url"]  # type: ignore[index]
    web = FakeWeb(
        {
            MANIFEST_URL: json.dumps(manifest).encode(),
            meta_url: json.dumps(meta).encode(),
            client_url: data,
        }
    )
    result = _library(dirs, web).download(None)
    assert result.version == "2.0"
    assert result.path.is_file()


def test_existing_jar_is_not_downloaded_again(dirs: tuple[Path, Path]) -> None:
    install(dirs[0], "1.0", "2020-01-01T00:00:00+00:00")
    web = FakeWeb({})
    result = _library(dirs, web).download("1.0")
    assert web.calls == []
    assert result.path == dirs[0] / "versions" / "1.0" / "1.0.jar"


def test_wrong_sha1_writes_nothing(dirs: tuple[Path, Path]) -> None:
    mc, cache = dirs
    data = install(mc, "1.0", "2020-01-01T00:00:00+00:00", jar=False)
    url = version_json("1.0", "x", "release", data)["downloads"]["client"]["url"]  # type: ignore[index]
    with pytest.raises(VanillaError, match="SHA-1"):
        _library(dirs, FakeWeb({url: data + b"tampered"})).download("1.0")
    assert not (cache / "versions" / "1.0" / "1.0.jar").exists()


@pytest.mark.parametrize(
    "url",
    [
        "http://piston-data.mojang.com/client.jar",
        "https://evil.example.com/client.jar",
        "https://mojang.com.evil.example/client.jar",
    ],
)
def test_untrusted_urls_are_refused(dirs: tuple[Path, Path], url: str) -> None:
    mc = dirs[0]
    data = install(mc, "1.0", "2020-01-01T00:00:00+00:00", jar=False)
    meta = version_json("1.0", "2020-01-01T00:00:00+00:00", "release", data)
    meta["downloads"]["client"]["url"] = url  # type: ignore[index]
    (mc / "versions" / "1.0" / "1.0.json").write_text(json.dumps(meta), encoding="utf-8")
    web = FakeWeb({url: data})
    with pytest.raises(VanillaError, match=r"mojang\.com"):
        _library(dirs, web).download("1.0")
    assert web.calls == []


# --------------------------------------------------------------------------- defaults


def test_default_dirs_on_windows(tmp_path: Path) -> None:
    env = {"APPDATA": str(tmp_path / "Roaming"), "LOCALAPPDATA": str(tmp_path / "Local")}
    library = VanillaLibrary.from_env(env, platform="win32", home=tmp_path)
    assert library.minecraft_dir == tmp_path / "Roaming" / ".minecraft"
    assert library.cache_dir == tmp_path / "Local" / "texture-gen"


def test_default_dirs_on_linux_and_mac(tmp_path: Path) -> None:
    linux = VanillaLibrary.from_env({}, platform="linux", home=tmp_path)
    assert linux.minecraft_dir == tmp_path / ".minecraft"
    assert linux.cache_dir == tmp_path / ".cache" / "texture-gen"
    mac = VanillaLibrary.from_env({}, platform="darwin", home=tmp_path)
    assert mac.minecraft_dir == tmp_path / "Library" / "Application Support" / "minecraft"


def test_env_overrides(tmp_path: Path) -> None:
    env = {"TEXGEN_MINECRAFT_DIR": str(tmp_path / "mc"), "TEXGEN_CACHE_DIR": str(tmp_path / "c")}
    library = VanillaLibrary.from_env(env, platform="win32", home=tmp_path)
    assert library.minecraft_dir == tmp_path / "mc"
    assert library.cache_dir == tmp_path / "c"


def test_sha1_helper_matches() -> None:
    assert sha1(b"abc") == "a9993e364706816aba3e25717850c26c9cd0d89d"
