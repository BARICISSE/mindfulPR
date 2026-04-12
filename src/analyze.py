"""CLI tool to analyze Python files in a directory and export cognitive load findings."""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

# Allow running from repo root: python -m src.analyze
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parser import parse_python_functions
from src.metrics import FunctionFinding, ScoreBreakdown, score_function, aggregate_score, rank_findings


def collect_python_files(directory: str) -> list[str]:
    """Recursively collect all .py files, skipping common non-source dirs."""
    skip_dirs = {"__pycache__", ".git", ".venv", "venv", "node_modules", ".tox", ".eggs", "dist", "build"}
    paths: list[str] = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for f in files:
            if f.endswith(".py"):
                paths.append(os.path.join(root, f))
    return sorted(paths)


def analyze_directory(directory: str) -> list[FunctionFinding]:
    """Parse all Python files in a directory and return scored findings."""
    findings: list[FunctionFinding] = []
    py_files = collect_python_files(directory)

    for file_path in py_files:
        try:
            source = Path(file_path).read_text(encoding="utf-8", errors="replace")
        except (OSError, UnicodeDecodeError):
            continue

        rel_path = os.path.relpath(file_path, directory)

        try:
            functions = parse_python_functions(source, file_path=rel_path)
        except SyntaxError:
            continue

        for fn in functions:
            breakdown = score_function(fn)
            findings.append(FunctionFinding(metrics=fn, breakdown=breakdown))

    return rank_findings(findings)


def build_summary(findings: list[FunctionFinding], repo_name: str) -> dict:
    """Build a summary dict suitable for JSON export."""
    band_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for f in findings:
        band_counts[f.breakdown.band] += 1

    overall = aggregate_score([f.breakdown for f in findings])

    # Per-metric averages
    total = len(findings) or 1
    avg_vars = sum(f.metrics.variable_count for f in findings) / total
    avg_nest = sum(f.metrics.max_nesting_depth for f in findings) / total
    avg_cc = sum(f.metrics.cyclomatic_complexity for f in findings) / total
    avg_loc = sum(f.metrics.loc for f in findings) / total

    # Per-metric average POINTS (contribution to score)
    avg_var_pts = sum(f.breakdown.variables_points for f in findings) / total
    avg_nest_pts = sum(f.breakdown.nesting_points for f in findings) / total
    avg_cc_pts = sum(f.breakdown.complexity_points for f in findings) / total
    avg_len_pts = sum(f.breakdown.length_points for f in findings) / total

    # Top HIGH-load functions
    high_funcs = [f for f in findings if f.breakdown.band == "HIGH"]

    return {
        "repo": repo_name,
        "total_functions": len(findings),
        "overall_score": overall,
        "band_distribution": band_counts,
        "band_percentages": {
            "HIGH": round(100 * band_counts["HIGH"] / total, 1),
            "MEDIUM": round(100 * band_counts["MEDIUM"] / total, 1),
            "LOW": round(100 * band_counts["LOW"] / total, 1),
        },
        "metric_averages": {
            "variables": round(avg_vars, 2),
            "nesting_depth": round(avg_nest, 2),
            "cyclomatic_complexity": round(avg_cc, 2),
            "function_length": round(avg_loc, 2),
        },
        "metric_point_averages": {
            "variables_points": round(avg_var_pts, 2),
            "nesting_points": round(avg_nest_pts, 2),
            "complexity_points": round(avg_cc_pts, 2),
            "length_points": round(avg_len_pts, 2),
        },
        "top_high_load_functions": [
            {
                "file": f.metrics.file_path,
                "function": f.metrics.qualified_name,
                "score": f.breakdown.score,
                "variables": f.metrics.variable_count,
                "nesting": f.metrics.max_nesting_depth,
                "complexity": f.metrics.cyclomatic_complexity,
                "loc": f.metrics.loc,
            }
            for f in high_funcs[:10]
        ],
        "all_functions": [
            {
                "file": f.metrics.file_path,
                "function": f.metrics.qualified_name,
                "score": f.breakdown.score,
                "band": f.breakdown.band,
                "variables": f.metrics.variable_count,
                "nesting": f.metrics.max_nesting_depth,
                "complexity": f.metrics.cyclomatic_complexity,
                "loc": f.metrics.loc,
                "variables_points": f.breakdown.variables_points,
                "nesting_points": f.breakdown.nesting_points,
                "complexity_points": f.breakdown.complexity_points,
                "length_points": f.breakdown.length_points,
            }
            for f in findings
        ],
    }


def print_table(findings: list[FunctionFinding], limit: int = 20) -> None:
    """Print a human-readable table of top findings."""
    header = f"{'File':<40} {'Function':<30} {'Score':>5} {'Vars':>4} {'Nest':>4} {'CC':>4} {'LOC':>4} {'Band':<6}"
    print(header)
    print("-" * len(header))
    for f in findings[:limit]:
        m = f.metrics
        b = f.breakdown
        print(f"{m.file_path:<40} {m.qualified_name:<30} {b.score:>5} {m.variable_count:>4} {m.max_nesting_depth:>4} {m.cyclomatic_complexity:>4} {m.loc:>4} {b.band:<6}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze cognitive load of Python code in a directory.")
    parser.add_argument("directory", help="Path to the directory to analyze")
    parser.add_argument("--name", default=None, help="Name for this repo/project (defaults to directory name)")
    parser.add_argument("--json", dest="json_path", default=None, help="Path to write JSON results")
    parser.add_argument("--top", type=int, default=20, help="Number of top functions to display (default: 20)")
    args = parser.parse_args()

    directory = os.path.abspath(args.directory)
    repo_name = args.name or os.path.basename(directory)

    if not os.path.isdir(directory):
        print(f"Error: {directory} is not a directory", file=sys.stderr)
        sys.exit(1)

    print(f"Analyzing: {directory}")
    findings = analyze_directory(directory)
    print(f"Found {len(findings)} Python functions\n")

    if not findings:
        print("No Python functions found.")
        return

    summary = build_summary(findings, repo_name)

    # Print overview
    print(f"Repository: {repo_name}")
    print(f"Overall cognitive load score: {summary['overall_score']}/100")
    print(f"Risk distribution: HIGH {summary['band_distribution']['HIGH']} "
          f"({summary['band_percentages']['HIGH']}%) | "
          f"MEDIUM {summary['band_distribution']['MEDIUM']} "
          f"({summary['band_percentages']['MEDIUM']}%) | "
          f"LOW {summary['band_distribution']['LOW']} "
          f"({summary['band_percentages']['LOW']}%)")
    print(f"\nMetric averages: vars={summary['metric_averages']['variables']}, "
          f"nesting={summary['metric_averages']['nesting_depth']}, "
          f"complexity={summary['metric_averages']['cyclomatic_complexity']}, "
          f"LOC={summary['metric_averages']['function_length']}")
    print(f"Avg point contribution: vars={summary['metric_point_averages']['variables_points']}, "
          f"nesting={summary['metric_point_averages']['nesting_points']}, "
          f"complexity={summary['metric_point_averages']['complexity_points']}, "
          f"length={summary['metric_point_averages']['length_points']}")

    print(f"\n--- Top {args.top} Highest Load Functions ---\n")
    print_table(findings, limit=args.top)

    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fp:
            json.dump(summary, fp, indent=2)
        print(f"\nJSON results written to: {args.json_path}")


if __name__ == "__main__":
    main()
