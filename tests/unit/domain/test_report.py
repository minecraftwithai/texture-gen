import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from texture_gen.domain.report import Issue, Metrics, Report, TextureResult
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Severity


def _issue(severity: str, code: str = "ORPHANS") -> Issue:
    return Issue.model_validate(
        {"severity": severity, "code": code, "message": "2 orphan pixels", "hint": "Enable x"}
    )


def test_metrics_default_to_unknown() -> None:
    metrics = Metrics()
    assert metrics.color_count is None
    assert metrics.tiling_score is None


@pytest.mark.parametrize("field", ["palette_compliance", "tiling_score", "coverage"])
def test_ratio_metrics_are_bounded(field: str) -> None:
    with pytest.raises(ValidationError):
        Metrics.model_validate({field: 1.5})


@pytest.mark.parametrize("code", ["orphans", "Too many", ""])
def test_issue_code_is_upper_snake(code: str) -> None:
    with pytest.raises(ValidationError) as exc:
        _issue("warning", code)
    assert exc.value.errors()[0]["loc"] == ("code",)


def test_report_passed_ignores_warnings() -> None:
    assert Report(metrics=Metrics(), issues=(_issue("info"), _issue("warning"))).passed
    assert not Report(metrics=Metrics(), issues=(_issue("error"),)).passed


def test_report_issues_by_severity() -> None:
    report = Report(metrics=Metrics(), issues=(_issue("info"), _issue("error", "FRAGMENTED")))
    assert [i.code for i in report.issues_with(Severity.ERROR)] == ["FRAGMENTED"]


def test_texture_result_round_trip(describe_block: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(describe_block)
    result = TextureResult(
        texture_paths=(Path("out/cyan_ore/cyan_ore.png"),),
        preview_paths=(Path("out/cyan_ore/cyan_ore_preview.png"),),
        report=Report(metrics=Metrics(color_count=6), issues=(_issue("warning"),), spec=spec),
    )
    assert TextureResult.model_validate_json(result.model_dump_json()) == result


def test_report_models_are_immutable() -> None:
    report = Report(metrics=Metrics())
    with pytest.raises(ValidationError):
        report.metrics = Metrics(color_count=1)  # type: ignore[misc]


def test_report_to_json_sorts_keys_and_rounds_floats() -> None:
    report = Report(
        metrics=Metrics(color_count=3, contrast=0.123456789, coverage=0.5),
        issues=(_issue("warning"),),
    )
    text = report.to_json()
    data = json.loads(text)
    assert list(data) == sorted(data)
    assert list(data["metrics"]) == sorted(data["metrics"])
    assert data["metrics"]["contrast"] == 0.1235
    assert data["issues"][0]["code"] == "ORPHANS"
    assert text == report.to_json()
    assert text.startswith('{\n  "issues"')
