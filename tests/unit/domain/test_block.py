"""SPEC-037 and SPEC-038: what a block spec accepts, and its states and stages."""

from typing import Any

import pytest
from pydantic import ValidationError

from helpers.block import altar, plant, stage
from helpers.grid import grid_gem
from texture_gen.domain.block import BlockSpec, state_file
from texture_gen.domain.spec import TextureSpec

GLOW = {"layers": [{"part": "column", "material": "gold"}]}


# --- SPEC-037 CA3 ----------------------------------------------------------------------------
def test_values_nobody_wrote() -> None:
    block = BlockSpec.model_validate({"states": {"lit=true": {}, "level=2": {}, "level=1": {}}})
    assert block.properties() == {"lit": ("false", "true"), "level": ("0", "1", "2")}


def test_every_combination_shows_the_state_that_says_more() -> None:
    drawn = {"layers": [{"material": "gold"}]}
    block = BlockSpec.model_validate(
        {"states": {"lit=true": drawn, "broken=true": drawn, "lit=true,broken=true": drawn}}
    )
    shown = {tuple(own.values()): state for own, state in block.combinations()}
    assert shown == {
        ("false", "false"): None,
        ("true", "false"): "lit=true",
        ("false", "true"): "broken=true",
        ("true", "true"): "lit=true,broken=true",
    }


def test_words_with_the_main_drawing() -> None:
    drawn = {"layers": [{"material": "gold"}]}
    block = BlockSpec.model_validate({"states": {"mood=calm": {}, "mood=angry": drawn}})
    assert [state for _, state in block.combinations()] == [None, "mood=angry"]


def test_the_names_of_the_files() -> None:
    assert state_file("lit=true") == "lit"
    assert state_file("lit=true,level=2") == "lit_level_2"


@pytest.mark.parametrize(
    ("state", "message"),
    [
        ("Lit=true", "property=value"),
        ("lit", "property=value"),
        ("lit=true,lit=false", "same property twice"),
        ("facing=north", "written by 'placement'"),
        ("top=true", "file name of another file"),
        ("mood=angry", "add the others"),
    ],
)
def test_states_that_are_wrong(state: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        BlockSpec.model_validate({"states": {state: {}}})


# --- the rest of the spec --------------------------------------------------------------------
@pytest.mark.parametrize(
    ("data", "message"),
    [
        (grid_gem(block={"placement": "simple"}), "only for kind='block'"),
        (altar(block={"shape": "cross"}), "one flat drawing"),
        (altar(block={"states": {"lit=true": {"model": "zombie"}}}), "needs 'layers'"),
        (
            altar(block={"states": {"lit=true": {"layers": [{"material": "ruby"}]}}}),
            r"block.states\['lit=true'\].*'ruby'",
        ),
        (plant(potted=True, shape="crop") | {}, "only for shape='cross'"),
        (plant(upper=stage(4)["layers"], shape="flat"), "only for shape='cross' or 'crop'"),
        (plant(ages=[0, 2]), "one number per stage"),
        (plant(stages=[stage(3), stage(6)], ages=[1, 2]), "starting at 0"),
        (altar(block={"potted": True}), "is for plants"),
        (
            {**altar(), "compose": {**altar()["compose"], "layers": []}},
            "exactly one of 'layers'",
        ),
    ],
)
def test_what_does_not_go_together(data: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        TextureSpec.model_validate(data)


def test_states_need_a_drawing() -> None:
    look = {"mode": "vanilla", "vanilla": {"texture": "block/stone", "recolor": []}}
    data = {"name": "a", "kind": "block", "block": {"states": {"lit=true": GLOW}}, **look}
    with pytest.raises(ValidationError):
        TextureSpec.model_validate(data)


# --- SPEC-038 CA2 ----------------------------------------------------------------------------
def test_fewer_drawings_than_ages() -> None:
    stages = [stage(n) for n in (3, 6, 9, 12)]
    potato = TextureSpec.model_validate(plant("crop", stages=stages, ages=[0, 2, 4, 7])).block
    assert potato is not None
    assert potato.growth() == [0, 0, 1, 1, 2, 2, 2, 3]
    plain = TextureSpec.model_validate(plant("crop", stages=stages)).block
    assert plain is not None
    assert plain.growth() == [0, 1, 2, 3]
