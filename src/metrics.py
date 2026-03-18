from __future__ import annotations

from dataclasses import dataclass

from .parser import FunctionMetrics


@dataclass(frozen=True)
class ScoreBreakdown:
    score: int
    band: str
    variables_points: float
    nesting_points: float
    complexity_points: float
    length_points: float


@dataclass(frozen=True)
class FunctionFinding:
    metrics: FunctionMetrics
    breakdown: ScoreBreakdown


VARIABLES_WEIGHT = 30.0
NESTING_WEIGHT = 30.0
COMPLEXITY_WEIGHT = 25.0
LENGTH_WEIGHT = 15.0


def score_function(metrics: FunctionMetrics) -> ScoreBreakdown:
    variables_points = _scaled_points(metrics.variable_count, green=5, red=10, weight=VARIABLES_WEIGHT)
    nesting_points = _scaled_points(metrics.max_nesting_depth, green=2, red=5, weight=NESTING_WEIGHT)
    complexity_points = _scaled_points(metrics.cyclomatic_complexity, green=5, red=15, weight=COMPLEXITY_WEIGHT)
    length_points = _scaled_points(metrics.loc, green=20, red=60, weight=LENGTH_WEIGHT)

    total = int(round(variables_points + nesting_points + complexity_points + length_points))
    band = _risk_band(total)

    return ScoreBreakdown(
        score=total,
        band=band,
        variables_points=round(variables_points, 2),
        nesting_points=round(nesting_points, 2),
        complexity_points=round(complexity_points, 2),
        length_points=round(length_points, 2),
    )


def aggregate_score(breakdowns: list[ScoreBreakdown]) -> int:
    if not breakdowns:
        return 0
    return int(round(sum(b.score for b in breakdowns) / len(breakdowns)))


def rank_findings(findings: list[FunctionFinding]) -> list[FunctionFinding]:
    return sorted(findings, key=lambda finding: finding.breakdown.score, reverse=True)


def _scaled_points(value: int, green: int, red: int, weight: float) -> float:
    if value <= green:
        return 0.0
    if value >= red:
        return weight
    fraction = (value - green) / float(red - green)
    return weight * fraction


def _risk_band(score: int) -> str:
    if score <= 33:
        return "LOW"
    if score <= 66:
        return "MEDIUM"
    return "HIGH"
