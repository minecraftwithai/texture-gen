"""Validation rules and metrics; each `Rule` returns issues with hints for Claude.

Importing this package registers the built-in rules. New rules use :func:`register_rule`.
"""

from texture_gen.core.validation import builtin as _builtin  # noqa: F401  (registers rules)
from texture_gen.core.validation.context import ValidationContext
from texture_gen.core.validation.metrics import measure, reduce_mask, tiling_score
from texture_gen.core.validation.rules import FunctionRule, Rule, list_rules, register_rule
from texture_gen.core.validation.validate import validate

__all__ = [
    "FunctionRule",
    "Rule",
    "ValidationContext",
    "list_rules",
    "measure",
    "reduce_mask",
    "register_rule",
    "tiling_score",
    "validate",
]
