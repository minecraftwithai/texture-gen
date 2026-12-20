"""Entity compose specs for the SPEC-020 tests: a new mob painted on the creeper model."""

import copy
from typing import Any

LEGS = ("right_hind_leg", "left_hind_leg", "right_front_leg", "left_front_leg")

FROST_CREEPER: dict[str, Any] = {
    "name": "frost_creeper",
    "kind": "entity",
    "mode": "compose",
    "seed": 3,
    "compose": {
        "model": "creeper",
        "materials": {
            "ice": {"color": "#7fb7d9", "shades": 4, "hue_shift": 0.04, "pattern": "noise"},
            "dark": {"color": "#1d2b45", "shades": 2, "hue_shift": 0.02},
            "glow": {"color": "#c8f4ff", "shades": 2, "hue_shift": 0.0, "emissive": True},
        },
        "layers": [
            {"part": "head", "material": "ice"},
            {"part": "body", "material": "ice"},
            *({"part": leg, "material": "ice", "face": "all"} for leg in LEGS),
            {"part": "body", "face": "sides", "material": "ice", "shading": "bevel"},
            {
                "part": "head",
                "face": "front",
                "shape": {"type": "rect", "x": 1, "y": 2, "width": 2, "height": 2},
                "material": "dark",
                "mirror": "x",
            },
            {
                "part": "head",
                "face": "front",
                "shape": {"type": "pixels", "points": [[1, 2], [2, 2]]},
                "material": "glow",
                "mirror": "x",
            },
            {
                "part": "head",
                "face": "front",
                "shape": {"type": "polygon", "points": [[3, 4], [5, 4], [5, 8], [3, 8]]},
                "material": "dark",
            },
        ],
    },
}


def frost_creeper(**changes: Any) -> dict[str, Any]:
    """A copy of :data:`FROST_CREEPER` with top-level ``changes``."""
    data = copy.deepcopy(FROST_CREEPER)
    data.update(changes)
    return data


def single_part(part: str, **layer: Any) -> dict[str, Any]:
    """A creeper spec that paints only ``part`` (one layer) with one flat material."""
    data = frost_creeper()
    data["compose"]["materials"] = {"red": {"color": "#c02020", "shades": 2, "hue_shift": 0.0}}
    data["compose"]["layers"] = [{"part": part, "material": "red", **layer}]
    return data
