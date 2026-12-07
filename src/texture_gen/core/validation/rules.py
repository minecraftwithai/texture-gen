"""Validation rules (Specification pattern) and their registry."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from texture_gen.core.validation.context import ValidationContext
from texture_gen.domain.report import Issue, Metrics
from texture_gen.domain.types import RGBAImage, TextureKind

type CheckFn = Callable[[RGBAImage, Metrics, ValidationContext], list[Issue]]


class Rule(Protocol):
    """A check that turns metrics (and the image, if needed) into issues with hints."""

    @property
    def code(self) -> str:
        """Stable UPPER_SNAKE code of the issues it reports."""
        ...

    @property
    def applies_to(self) -> frozenset[TextureKind]:
        """Kinds of texture the rule runs on."""
        ...

    def check(self, img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
        """Return the issues found (empty if none)."""
        ...


@dataclass(frozen=True)
class FunctionRule:
    """A :class:`Rule` made from a check function (what :func:`register_rule` builds)."""

    code: str
    applies_to: frozenset[TextureKind]
    fn: CheckFn

    def check(self, img: RGBAImage, metrics: Metrics, ctx: ValidationContext) -> list[Issue]:
        """Run the check function."""
        return self.fn(img, metrics, ctx)


_RULES: dict[str, Rule] = {}


def register_rule(code: str, applies_to: frozenset[TextureKind]) -> Callable[[CheckFn], CheckFn]:
    """Register the decorated check function as the rule ``code``.

    Args:
        code: Issue code the rule reports, unique.
        applies_to: Texture kinds the rule runs on.

    Raises:
        ValueError: If a rule with that code is already registered.
    """
    if code in _RULES:
        msg = f"rule {code!r} is already registered"
        raise ValueError(msg)

    def decorator(fn: CheckFn) -> CheckFn:
        _RULES[code] = FunctionRule(code=code, applies_to=applies_to, fn=fn)
        return fn

    return decorator


def list_rules() -> list[Rule]:
    """Return the registered rules, sorted by code."""
    return [_RULES[code] for code in sorted(_RULES)]
