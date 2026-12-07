"""Run the registered rules and build the report."""

from texture_gen.core.validation.context import ValidationContext
from texture_gen.core.validation.metrics import measure
from texture_gen.core.validation.rules import list_rules
from texture_gen.domain.report import Issue, Report
from texture_gen.domain.types import RGBAImage, Severity

_SEVERITY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def _order(issue: Issue) -> tuple[int, str]:
    return _SEVERITY_ORDER[issue.severity], issue.code


def validate(img: RGBAImage, ctx: ValidationContext) -> Report:
    """Measure ``img`` and run every registered rule that applies to ``ctx.kind``.

    Args:
        img: RGBA image ``(H, W, 4)``.
        ctx: Kind, palette, limits and the spec, if any.

    Returns:
        Metrics, issues sorted by severity (errors first) then code, and ``ctx.spec``.
    """
    metrics = measure(img, ctx)
    issues = [
        issue
        for rule in list_rules()
        if ctx.kind in rule.applies_to
        for issue in rule.check(img, metrics, ctx)
    ]
    return Report(metrics=metrics, issues=tuple(sorted(issues, key=_order)), spec=ctx.spec)
