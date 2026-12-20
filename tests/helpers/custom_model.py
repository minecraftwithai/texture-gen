"""A mob with a shape that does not exist in the game (SPEC-021): a crab."""

import copy
from typing import Any

CRAB_MODEL: dict[str, Any] = {
    "parts": [
        {
            "name": "body",
            "pivot": [0, 4, 0],
            "cubes": [{"origin": [-6, 3, -5], "size": [12, 5, 10]}],
        },
        {
            "name": "right_claw",
            "pivot": [6, 5, -5],
            "cubes": [{"origin": [6, 4, -9], "size": [4, 3, 5]}],
        },
        {
            "name": "left_claw",
            "pivot": [-6, 5, -5],
            "cubes": [{"origin": [-10, 4, -9], "size": [4, 3, 5]}],
        },
        *(
            {
                "name": f"{side}_leg_{i}",
                "pivot": [x, 3, z],
                "cubes": [{"origin": [x - 1, 0, z - 1], "size": [2, 3, 2]}],
            }
            for side, x in (("right", 5), ("left", -5))
            for i, z in enumerate((-2, 2))
        ),
        {
            "name": "eyes",
            "pivot": [0, 8, -4],
            "cubes": [
                {"origin": [-3, 8, -5], "size": [2, 2, 2]},
                {"origin": [1, 8, -5], "size": [2, 2, 2]},
            ],
        },
    ]
}

CRAB: dict[str, Any] = {
    "name": "ruby_crab",
    "kind": "entity",
    "mode": "compose",
    "seed": 5,
    "compose": {
        "model": CRAB_MODEL,
        "materials": {
            "shell": {"color": "#b3283a", "shades": 4, "hue_shift": 0.03, "pattern": "noise"},
            "eye": {"color": "#1b1b22", "shades": 2, "hue_shift": 0.0},
        },
        "layers": [
            *(
                {"part": part["name"], "material": "shell"}
                for part in CRAB_MODEL["parts"]
                if part["name"] != "eyes"
            ),
            {"part": "body", "face": "sides", "material": "shell", "shading": "bevel"},
            {"part": "eyes", "material": "eye"},
        ],
    },
}


def crab(**changes: Any) -> dict[str, Any]:
    """A copy of :data:`CRAB` with top-level ``changes``."""
    data = copy.deepcopy(CRAB)
    data.update(changes)
    return data


def crab_model() -> dict[str, Any]:
    """A copy of :data:`CRAB_MODEL`."""
    return copy.deepcopy(CRAB_MODEL)
