import ast
import json
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from fixtures.images import gem_item, periodic_noise_block, rgba_of, solid
from texture_gen.core.color.presets import get_preset
from texture_gen.core.validation import (
    ValidationContext,
    list_rules,
    register_rule,
    thresholds,
    validate,
)
from texture_gen.core.validation import rules as rules_module
from texture_gen.domain.report import Issue, Metrics
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Severity, TextureKind

STONE = tuple(c.to_hex() for c in get_preset("vanilla_stone").colors)
DIAMOND = tuple(c.to_hex() for c in get_preset("vanilla_diamond").colors)


@pytest.fixture
def isolated_rules(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(rules_module, "_RULES", dict(rules_module._RULES))
    yield


# --- context ---------------------------------------------------------------------------------
def test_context_from_block_spec() -> None:
    spec = TextureSpec.model_validate(
        {
            "name": "test_block",
            "kind": "block",
            "mode": "reference",
            "reference": {"path": "refs/stone.png"},
            "post": {"tiling": "none", "max_colors": 6},
        }
    )
    ctx = ValidationContext.from_spec(spec)
    assert ctx.kind is TextureKind.BLOCK
    assert ctx.max_colors == 6
    assert not ctx.expect_seamless
    assert not ctx.allow_black_outline
    assert ctx.spec is spec


@pytest.mark.parametrize(("color", "allowed"), [("#000000", True), ("#2a1010", False)])
def test_context_allows_black_outline_only_when_asked(color: str, allowed: bool) -> None:
    spec = TextureSpec.model_validate(
        {
            "name": "test_item",
            "kind": "item",
            "mode": "reference",
            "reference": {"path": "refs/sword.png"},
            "post": {"outline": "single", "outline_color": color},
        }
    )
    assert ValidationContext.from_spec(spec).allow_black_outline is allowed


def test_report_carries_metrics_and_spec() -> None:
    spec = TextureSpec.model_validate(
        {"name": "b", "kind": "block", "mode": "reference", "reference": {"path": "b.png"}}
    )
    report = validate(periodic_noise_block(STONE, seed=2), ValidationContext.from_spec(spec))
    assert report.spec == spec
    assert report.metrics.tiling_score is not None
    assert report.metrics.coverage is None


def test_issues_are_sorted_by_severity_then_code() -> None:
    img = np.zeros((16, 16, 4), dtype=np.uint8)
    for x in range(16):
        img[:, x] = rgba_of(STONE[x * len(STONE) // 16])
    img[5, 5] = (200, 10, 10, 255)  # orphan and an extra color
    ctx = ValidationContext(kind=TextureKind.BLOCK, max_colors=3)
    issues = validate(img, ctx).issues
    order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
    keys = [(order[i.severity], i.code) for i in issues]
    assert keys == sorted(keys)
    assert [i.code for i in issues][:2] == ["NOT_SEAMLESS", "TOO_MANY_COLORS"]
    assert not validate(img, ctx).passed


# --- CA3 -------------------------------------------------------------------------------------
def test_report_json_is_stable_and_readable() -> None:
    img = gem_item(DIAMOND)
    first = validate(img, ValidationContext(kind=TextureKind.ITEM)).to_json()
    second = validate(img.copy(), ValidationContext(kind=TextureKind.ITEM)).to_json()
    assert first == second
    data = json.loads(first)
    assert list(data) == sorted(data)
    assert list(data["metrics"]) == sorted(data["metrics"])
    assert data["issues"][0]["code"] == "ORPHANS"


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.usefixtures("isolated_rules")
def test_registered_rule_runs_in_validate() -> None:
    @register_rule("ALWAYS_WARN", applies_to=frozenset({TextureKind.BLOCK}))
    def always_warn(img: np.ndarray, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
        return [Issue(severity=Severity.WARNING, code="ALWAYS_WARN", message=f"{img.shape}")]

    assert "ALWAYS_WARN" in {rule.code for rule in list_rules()}
    block = solid(4, 4, (90, 90, 90))

    def codes(kind: TextureKind) -> set[str]:
        return {i.code for i in validate(block, ValidationContext(kind=kind)).issues}

    assert "ALWAYS_WARN" in codes(TextureKind.BLOCK)
    assert "ALWAYS_WARN" not in codes(TextureKind.ITEM)


@pytest.mark.usefixtures("isolated_rules")
def test_duplicate_rule_code_is_rejected() -> None:
    with pytest.raises(ValueError, match="ORPHANS"):
        register_rule("ORPHANS", applies_to=frozenset(TextureKind))(lambda img, m, c: [])


# --- CA5 -------------------------------------------------------------------------------------
def test_every_threshold_is_documented() -> None:
    tree = ast.parse(Path(thresholds.__file__).read_text(encoding="utf-8"))
    body = tree.body
    names = []
    for node, following in zip(body, [*body[1:], None], strict=True):
        if isinstance(node, ast.Assign | ast.AnnAssign):
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            assert isinstance(target, ast.Name)
            names.append(target.id)
            assert isinstance(following, ast.Expr), f"{target.id} has no docstring"
            assert isinstance(following.value, ast.Constant)
            assert isinstance(following.value.value, str)
    assert {"SEAMLESS_MIN", "CONTRAST_MIN", "COVERAGE_MIN", "COVERAGE_MAX"} <= set(names)
