from __future__ import annotations

from .parser import FunctionMetrics


def deterministic_suggestions(metrics: FunctionMetrics) -> list[str]:
    """Return fallback refactor suggestions without external model calls."""
    suggestions: list[str] = []

    if metrics.max_nesting_depth > 3:
        suggestions.append("Reduce nesting depth with guard clauses or early returns.")
    if metrics.variable_count > 7:
        suggestions.append("Split logic into smaller helpers to reduce active variables in scope.")
    if metrics.cyclomatic_complexity > 10:
        suggestions.append("Break complex branching into separate functions with descriptive names.")
    if metrics.loc > 40:
        suggestions.append("Extract cohesive blocks into smaller functions with single responsibilities.")

    if not suggestions:
        suggestions.append("No high-load signals detected. Keep function structure as-is.")

    return suggestions
