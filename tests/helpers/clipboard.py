"""A made-up clipboard (SPEC-032)."""

import socket
from collections.abc import Mapping, Sequence
from pathlib import Path

from texture_gen.infra.clipboard import Clipboard


class FakeScreen:
    """Answers like ``wl-paste`` and ``xclip`` and remembers what was asked."""

    def __init__(self, content: dict[str, bytes], programs: tuple[str, ...] = ("wl-paste",)):
        self.content = content
        self.programs = programs
        self.asked: list[str] = []
        self.env: dict[str, str] = {}

    def run(self, command: Sequence[str], env: Mapping[str, str]) -> bytes | None:
        self.env = dict(env)
        kind = command[-1]
        self.asked.append(kind)
        if kind in ("--list-types", "TARGETS"):
            return "\n".join(self.content).encode()
        return self.content[kind]

    def find(self, name: str) -> str | None:
        return f"/usr/bin/{name}" if name in self.programs else None

    def clipboard(self, environ: dict[str, str] | None = None, runtime: Path | None = None):
        env = {"WAYLAND_DISPLAY": "wayland-0"} if environ is None else environ
        return Clipboard(env, "linux", self.run, self.find, runtime or Path("/nowhere"))


def make_socket(path: Path) -> socket.socket:
    """A socket file, like the one of a Wayland session."""
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    return server
