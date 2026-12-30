"""SPEC-029: the animation part of a spec and the game's timing file."""

from typing import Any

import pytest
from pydantic import ValidationError

from texture_gen.domain.animation import Animation, Timing
from texture_gen.domain.spec import TextureSpec

GRID = {"shape": {"type": "grid", "rows": ["aa", "ab"]}}
COMPOSE = {"legend": {"a": "#102030", "b": "#405060"}, "layers": [GRID]}
PULSE = {"effects": [{"type": "pulse"}]}


def _spec(animation: Any, **changes: Any) -> TextureSpec:
    data = {"name": "x", "kind": "block", "mode": "compose", "compose": COMPOSE}
    return TextureSpec.model_validate({**data, "animation": animation, **changes})


@pytest.mark.parametrize(
    ("animation", "changes", "message"),
    [
        ({}, {}, "set 'frames'"),
        ({"frames": [{}]}, {}, "2 or more"),
        ("vanilla", {}, "mode='vanilla'"),
        ({"effects": [{"type": "scroll"}]}, {}, "'x' or 'y'"),
        ({"effects": [{"type": "pulse", "amount": 0}]}, {}, "changes nothing"),
        (
            {"frames": [{}, {"layers": [{"shape": {"type": "grid", "rows": ["z"]}}]}]},
            {},
            r"frames\[1\]: layers\[1\] uses 'z'",
        ),
        ({"frames": [{}, {"faces": {"top": [GRID]}}]}, {}, "needs compose.faces"),
        (
            {"frames": [{}, {"faces": {"front": [GRID]}}]},
            {"compose": {**COMPOSE, "layers": [], "faces": {"all": [GRID]}}},
            r"frames\[1\]: face 'front' is not in compose.faces",
        ),
        (
            {"frames": [{}, {"layers": [GRID]}]},
            {"compose": {**COMPOSE, "layers": [], "faces": {"all": [GRID]}}},
            "in 'faces' too",
        ),
        (
            PULSE,
            {
                "kind": "entity",
                "compose": {
                    "model": "zombie",
                    "materials": {"m": {"color": "#445566"}},
                    "layers": [{"part": "head", "material": "m"}],
                },
            },
            "does not animate mob",
        ),
        (
            {"frames": [{}, {}]},
            {
                "mode": "vanilla",
                "compose": None,
                "vanilla": {"texture": "block/stone", "recolor": [{"to": "#112233"}]},
            },
            "use mode='compose'",
        ),
    ],
)
def test_mistakes_say_what_to_correct(
    animation: Any, changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _spec(animation, **changes)


def test_timing_of_effects_and_frames() -> None:
    plain = Animation.model_validate({**PULSE, "count": 3, "frametime": 4}).timing()
    assert plain.to_mcmeta(3) == {"animation": {"frametime": 4}}
    rest = Animation.model_validate({**PULSE, "count": 3, "rest": 20, "interpolate": True})
    assert rest.timing().to_mcmeta(3) == {
        "animation": {
            "frametime": 2,
            "interpolate": True,
            "frames": [{"index": 0, "time": 22}, 1, 2],
        }
    }
    drawn = Animation.model_validate({"frames": [{}, {"time": 7}, {}, {}], "pingpong": True})
    assert drawn.timing().schedule == ((0, 2), (1, 7), (2, 2), (3, 2), (2, 2), (1, 7))


@pytest.mark.parametrize(
    "section",
    [
        {"frametime": 2, "frames": [0, 1, 2, 1]},
        {"frametime": 300, "interpolate": True},
        {"frametime": 1, "frames": [{"index": 2, "time": 9}, 0, 1]},
    ],
)
def test_the_games_file_is_read_and_written_back(section: dict[str, Any]) -> None:
    assert Timing.from_mcmeta(section, 3).to_mcmeta(3) == {"animation": section}


def test_a_file_without_a_list_plays_every_frame() -> None:
    assert Timing.from_mcmeta({}, 3).schedule == ((0, 1), (1, 1), (2, 1))
