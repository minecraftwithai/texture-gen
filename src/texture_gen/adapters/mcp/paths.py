"""Which files the MCP server may read: the work dir and the allowed dirs (SPEC-013)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from texture_gen.errors import SpecError

ENV_WORKDIR = "TEXGEN_WORKDIR"
"""Environment variable with the work dir (default ``~/texture-gen-out``)."""
ENV_ALLOWED_DIRS = "TEXGEN_ALLOWED_DIRS"
"""Environment variable with the readable dirs, separated by ``os.pathsep`` (default: home)."""
DEFAULT_WORKDIR_NAME = "texture-gen-out"


@dataclass(frozen=True)
class PathPolicy:
    """Resolves tool paths and refuses the ones outside the allowed dirs.

    Attributes:
        workdir: Where textures are written; relative tool paths start here.
        allowed: Dirs whose files (and subdirs) the tools may use; includes ``workdir``.
    """

    workdir: Path
    allowed: tuple[Path, ...]

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> Self:
        """Read ``TEXGEN_WORKDIR`` and ``TEXGEN_ALLOWED_DIRS``.

        Args:
            environ: Environment variables (usually ``os.environ``).

        Returns:
            The policy: work dir plus the listed dirs, or plus the home dir when none is listed.
        """
        home = Path.home()
        workdir = Path(environ.get(ENV_WORKDIR) or home / DEFAULT_WORKDIR_NAME).expanduser()
        listed = [
            Path(item).expanduser()
            for item in environ.get(ENV_ALLOWED_DIRS, "").split(os.pathsep)
            if item
        ]
        return cls(workdir=workdir, allowed=(workdir, *(listed or [home])))

    def check(self, path: Path) -> Path:
        """Resolve ``path`` (relative to the work dir, symlinks followed) and check it is allowed.

        Args:
            path: A path given to a tool.

        Returns:
            The absolute, resolved path.

        Raises:
            SpecError: If it is outside every allowed dir.
        """
        candidate = path.expanduser()
        if not candidate.is_absolute():
            candidate = self.workdir / candidate
        resolved = candidate.resolve()
        if any(resolved.is_relative_to(folder.resolve()) for folder in self.allowed):
            return resolved
        folders = ", ".join(str(folder) for folder in self.allowed)
        msg = (
            f"path {path} is not allowed: use a file under {folders}, or add its folder to "
            f"{ENV_ALLOWED_DIRS} in the MCP server configuration"
        )
        raise SpecError(msg)
