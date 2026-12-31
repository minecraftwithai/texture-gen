"""Specs of blocks with boxes and of plants, shared by the tests of SPEC-037 and SPEC-038."""

from typing import Any

BOXES = [
    {"name": "base", "cubes": [{"origin": [0, 0, 0], "size": [16, 4, 16]}]},
    {"name": "column", "cubes": [{"origin": [5, 4, 5], "size": [6, 8, 6]}]},
]


def altar(
    parts: list[dict[str, Any]] | None = None,
    layers: list[dict[str, Any]] | None = None,
    **changes: Any,
) -> dict[str, Any]:
    """A block of boxes, painted all over, with a legend for the states."""
    own = parts or BOXES
    compose = {
        "model": {"parts": own},
        "legend": {"g": "#59e0d0", "t": "#59e0d080"},
        "materials": {"stone": {"color": "#6f7280"}, "gold": {"color": "#d9a441"}},
        "layers": layers or [{"material": "stone"}],
    }
    return {"name": "altar", "kind": "block", "mode": "compose", "compose": compose} | changes


def _rows(height: int, width: int = 3) -> dict[str, Any]:
    """A stem of ``height`` pixels in the middle of the bottom."""
    rows = ["g" * width] * height
    return {"shape": {"type": "grid", "x": 7, "y": 16 - height, "rows": rows}}


def plant(shape: str = "cross", height: int = 10, **block: Any) -> dict[str, Any]:
    """A plain stem as a plant."""
    layers = [] if "stages" in block else [_rows(height)]
    return {
        "name": "reed",
        "kind": "block",
        "mode": "compose",
        "compose": {"legend": {"g": "#3f7f2a", "p": "#a050d0"}, "layers": layers},
        "block": {"shape": shape, **block},
    }


def stage(height: int, upper: int | None = None) -> dict[str, Any]:
    """A stage with a stem of ``height`` pixels and maybe an upper half of ``upper``."""
    out: dict[str, Any] = {"layers": [_rows(height)]}
    return out if upper is None else out | {"upper": [_rows(upper)]}
