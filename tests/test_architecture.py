"""Guards the layer dependency rule (PLAN §3.1, SPEC-000).

Every module under ``src/texture_gen`` is parsed with :mod:`ast` and each import is checked
against the rules table below. Standard-library imports are always allowed. Imports inside
``if TYPE_CHECKING:`` blocks are checked too: the rule is about design, not runtime cost.

To change what a layer may import, update the SPEC first, then ``RULES``.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

PACKAGE = "texture_gen"
SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
ROOT_LAYER = ""  # the package's own ``__init__.py``


@dataclass(frozen=True)
class LayerRule:
    """What a layer may import.

    Attributes:
        internal: Project layers (first component after ``texture_gen.``) it may import.
        external: Third-party top-level modules it may import; ``None`` means any.
    """

    internal: frozenset[str]
    external: frozenset[str] | None


def _rule(internal: set[str], external: set[str] | None) -> LayerRule:
    return LayerRule(frozenset(internal), None if external is None else frozenset(external))


RULES: dict[str, LayerRule] = {
    ROOT_LAYER: _rule(set(), set()),
    "errors": _rule({"errors"}, set()),
    "domain": _rule({"domain", "errors"}, {"pydantic", "numpy"}),
    "core": _rule({"core", "domain", "errors"}, {"numpy", "scipy", "PIL"}),
    "pipeline": _rule({"pipeline", "core", "domain", "errors"}, {"numpy"}),
    "application": _rule({"application", "pipeline", "core", "domain", "infra", "errors"}, None),
    "infra": _rule({"infra", "domain", "errors"}, {"PIL", "numpy", "rembg"}),
    "adapters": _rule({"adapters", "application", "domain", "errors"}, None),
}


@dataclass(frozen=True)
class Violation:
    """A forbidden import found in a module."""

    path: Path
    line: int
    imported: str
    reason: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: imports {self.imported!r} ({self.reason})"


def _module_name(path: Path, src_root: Path) -> tuple[str, bool]:
    """Return the dotted module name of ``path`` and whether it is a package ``__init__``."""
    parts = list(path.relative_to(src_root).with_suffix("").parts)
    is_package = parts[-1] == "__init__"
    if is_package:
        parts.pop()
    return ".".join(parts), is_package


def _layer_of(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else ROOT_LAYER


def _imported_modules(tree: ast.Module, module: str, is_package: bool) -> list[tuple[int, str]]:
    """List ``(line, absolute module name)`` for every import, resolving relative ones."""
    package_parts = module.split(".") if is_package else module.split(".")[:-1]
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                found.append((node.lineno, node.module or ""))
                continue
            base = ".".join(package_parts[: len(package_parts) - node.level + 1])
            if node.module:
                found.append((node.lineno, f"{base}.{node.module}"))
            else:
                found.extend((node.lineno, f"{base}.{alias.name}") for alias in node.names)
    return found


def _check_import(layer: str, rule: LayerRule, imported: str) -> str | None:
    """Return the reason ``imported`` is forbidden for ``layer``, or ``None`` if allowed."""
    top = imported.split(".", maxsplit=1)[0]
    if top == PACKAGE:
        target = _layer_of(imported)
        if target not in rule.internal:
            shown = target or f"{PACKAGE} (package root)"
            return f"layer {layer!r} must not import layer {shown!r}"
        return None
    if top in sys.stdlib_module_names:
        return None
    if rule.external is not None and top not in rule.external:
        return f"layer {layer!r} must not import third-party module {top!r}"
    return None


def find_violations(src_root: Path) -> list[Violation]:
    """Scan ``src_root/texture_gen`` and return every import that breaks ``RULES``."""
    violations: list[Violation] = []
    for path in sorted((src_root / PACKAGE).rglob("*.py")):
        module, is_package = _module_name(path, src_root)
        layer = _layer_of(module)
        rule = RULES.get(layer)
        if rule is None:
            violations.append(Violation(path, 1, module, f"unknown layer {layer!r}"))
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for line, imported in _imported_modules(tree, module, is_package):
            reason = _check_import(layer, rule, imported)
            if reason is not None:
                violations.append(Violation(path, line, imported, reason))
    return violations


# --------------------------------------------------------------------------- tests


def test_project_respects_layer_rules() -> None:
    assert (SRC_ROOT / PACKAGE / "__init__.py").is_file()
    violations = find_violations(SRC_ROOT)
    assert violations == [], "\n".join(map(str, violations))


def _write(root: Path, relative: str, source: str) -> None:
    path = root / PACKAGE / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


@pytest.mark.parametrize(
    ("relative", "source"),
    [
        ("core/bad.py", "from texture_gen.pipeline import Pipeline\n"),
        ("core/color/bad.py", "from ...adapters import cli\n"),
        ("core/bad.py", "from .. import application\n"),
        ("core/bad.py", "import typer\n"),
        ("core/preprocess/bad.py", "def load():\n    import rembg\n"),
        ("domain/bad.py", "from PIL import Image\n"),
        ("domain/bad.py", "import texture_gen.core\n"),
        ("domain/bad.py", "import texture_gen\n"),
        ("pipeline/bad.py", "from texture_gen.application import TextureService\n"),
        ("pipeline/bad.py", "import scipy\n"),
        ("pipeline/bad.py", "from texture_gen.infra import image_io\n"),
        ("infra/bad.py", "from texture_gen.core import downscale\n"),
        ("adapters/cli/bad.py", "from texture_gen.core.color import oklab\n"),
        ("adapters/mcp/bad.py", "from texture_gen.pipeline import builders\n"),
        ("adapters/mcp/bad.py", "from ...infra import image_io\n"),
        ("errors.py", "from texture_gen.domain import spec\n"),
        ("newlayer/mod.py", "import os\n"),
    ],
)
def test_forbidden_import_is_reported(tmp_path: Path, relative: str, source: str) -> None:
    _write(tmp_path, relative, source)
    violations = find_violations(tmp_path)
    assert len(violations) == 1, violations
    assert violations[0].path == tmp_path / PACKAGE / relative


@pytest.mark.parametrize(
    ("relative", "source"),
    [
        ("core/ok.py", "import numpy as np\nfrom texture_gen.domain import types\n"),
        ("core/color/ok.py", "from . import oklab\nfrom ..downscale import mode\n"),
        ("core/ok.py", "from __future__ import annotations\nimport itertools\n"),
        (
            "domain/ok.py",
            "from pydantic import BaseModel\nfrom texture_gen.errors import SpecError\n",
        ),
        ("pipeline/ok.py", "from texture_gen.core import downscale\n"),
        ("pipeline/ok.py", "import numpy as np\n"),
        ("application/ok.py", "from texture_gen.infra import image_io\n"),
        ("infra/ok.py", "from PIL import Image\nfrom texture_gen.domain import spec\n"),
        ("infra/ok.py", "def load():\n    import rembg\n"),
        ("adapters/cli/ok.py", "import typer\nfrom texture_gen.application import service\n"),
        (
            "adapters/mcp/ok.py",
            "from mcp.server import MCPServer\nfrom ...errors import SpecError\n",
        ),
        ("__init__.py", "from importlib.metadata import version\n"),
    ],
)
def test_allowed_import_is_accepted(tmp_path: Path, relative: str, source: str) -> None:
    _write(tmp_path, relative, source)
    assert find_violations(tmp_path) == []
