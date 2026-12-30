"""SPEC-032: what is read from the clipboard, and what is not."""

import os
from pathlib import Path

import pytest

from helpers.clipboard import FakeScreen, make_socket
from texture_gen.infra.clipboard import (
    ClipboardUnavailableError,
    Copied,
    image_folders,
    recent_images,
)


def test_the_best_image_is_taken() -> None:
    screen = FakeScreen({"text/html": b"<img>", "image/jpeg": b"jpg", "image/png": b"png"})
    assert screen.clipboard().read() == Copied(data=b"png")
    assert screen.asked == ["--list-types", "image/png"]


# --- CA2, CA3 --------------------------------------------------------------------------------
def test_a_copied_file(tmp_path: Path) -> None:
    image = tmp_path / "minha clava.png"
    image.write_bytes(b"x")
    listed = f"file:///nope.png\r\nfile://{tmp_path}/minha%20clava.png\r\n".encode()
    screen = FakeScreen({"text/uri-list": listed, "text/plain": b"secret"})
    assert screen.clipboard().read() == Copied(file=image)
    assert "text/plain" not in screen.asked


@pytest.mark.parametrize("listed", [b"https://example.com/a.png", b"file:///etc/passwd", b""])
def test_other_addresses_are_not_images(listed: bytes) -> None:
    assert FakeScreen({"text/uri-list": listed}).clipboard().read() is None


def test_text_is_never_read() -> None:
    screen = FakeScreen({"text/plain": b"my password", "UTF8_STRING": b"my password"})
    assert screen.clipboard().read() is None
    assert screen.asked == ["--list-types"]


# --- CA4 -------------------------------------------------------------------------------------
def test_the_screen_is_found_without_its_variables(tmp_path: Path) -> None:
    folder = tmp_path / "run"
    folder.mkdir()
    (folder / "wayland-1.lock").touch()
    os.chdir(folder)
    with make_socket(Path("wayland-1")):  # relative: the name of a socket has to be short
        screen = FakeScreen({"image/png": b"png"})
        assert screen.clipboard({}, folder).read() == Copied(data=b"png")
    assert screen.env["WAYLAND_DISPLAY"] == "wayland-1"
    assert screen.env["XDG_RUNTIME_DIR"] == str(folder)


def test_x11() -> None:
    screen = FakeScreen({"image/png": b"png"}, programs=("xclip",))
    assert screen.clipboard({"DISPLAY": ":0"}).read() == Copied(data=b"png")
    assert screen.asked == ["TARGETS", "image/png"]


# --- CA5 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("environ", "package"),
    [({"WAYLAND_DISPLAY": "w"}, "wl-clipboard"), ({"DISPLAY": ":0"}, "xclip")],
)
def test_what_to_install(environ: dict[str, str], package: str) -> None:
    with pytest.raises(ClipboardUnavailableError, match=f"apt install {package}"):
        FakeScreen({}, programs=()).clipboard(environ).read()


# --- the recent ones -------------------------------------------------------------------------
def test_folders_by_the_names_of_the_system(tmp_path: Path) -> None:
    for name in ("Imagens/Capturas de tela", "Downloads", "Fotos", ".config"):
        (tmp_path / name).mkdir(parents=True)
    names = 'XDG_PICTURES_DIR="$HOME/Imagens"\nXDG_DESKTOP_DIR="$HOME/"\n'
    (tmp_path / ".config/user-dirs.dirs").write_text(names)
    expected = [tmp_path / n for n in ("Downloads", "Imagens", "Imagens/Capturas de tela")]
    assert image_folders(tmp_path) == expected


def test_only_images_of_the_last_day(tmp_path: Path) -> None:
    now = 1_800_000_000.0
    (tmp_path / "folder.png").mkdir()
    ages = {f"a{i}.png": i * 60 for i in range(1, 12)} | {"old.png": 90_000, "notes.txt": 1}
    for name, age in ages.items():
        (tmp_path / name).write_bytes(b"x" * 1500)
        os.utime(tmp_path / name, (now - age, now - age))
    found = recent_images([tmp_path, tmp_path / "missing"], now)
    assert [image.path.name for image in found] == [f"a{i}.png" for i in range(1, 9)]
    assert found[0].size_kb == 2
    assert found[0].modified.timestamp() == now - 60
