"""CLI tool to analyze Python files in a directory or GitHub repo and export cognitive load findings."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

# Allow running from repo root: python -m src.analyze
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parser import parse_python_functions
from src.js_parser import is_js_available, parse_js_functions
from src.metrics import FunctionFinding, ScoreBreakdown, score_function, aggregate_score, rank_findings

SUPPORTED_EXTENSIONS = {".py", ".js", ".mjs", ".cjs"}


def collect_source_files(directory: str) -> list[str]:
    """Recursively collect all supported source files, skipping non-source dirs."""
    skip_dirs = {"__pycache__", ".git", ".venv", "venv", "node_modules", ".tox", ".eggs", "dist", "build"}
    paths: list[str] = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for f in files:
            ext = os.path.splitext(f)[1]
            if ext in SUPPORTED_EXTENSIONS:
                paths.append(os.path.join(root, f))
    return sorted(paths)


def _parse_file(source: str, rel_path: str) -> list:
    ext = os.path.splitext(rel_path)[1]
    if ext == ".py":
        try:
            return parse_python_functions(source, file_path=rel_path)
        except SyntaxError:
            return []
    if ext in (".js", ".mjs", ".cjs") and is_js_available():
        return parse_js_functions(source, file_path=rel_path)
    return []


def analyze_directory(directory: str) -> list[FunctionFinding]:
    """Parse all supported source files in a directory and return scored findings."""
    findings: list[FunctionFinding] = []
    source_files = collect_source_files(directory)

    for file_path in source_files:
        try:
            source = Path(file_path).read_text(encoding="utf-8", errors="replace")
        except (OSError, UnicodeDecodeError):
            continue

        rel_path = os.path.relpath(file_path, directory)
        functions = _parse_file(source, rel_path)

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


def _is_github_url(target: str) -> bool:
    return bool(re.match(r"https?://github\.com/[\w.\-]+/[\w.\-]+", target))


def _repo_name_from_url(url: str) -> str:
    match = re.search(r"github\.com/([\w.\-]+)/([\w.\-]+)", url)
    if not match:
        return "unknown"
    return match.group(2).removesuffix(".git")


def _clone_repo(url: str) -> str:
    """Shallow-clone a public GitHub repo to a temp directory. Returns the path."""
    tmp_dir = tempfile.mkdtemp(prefix="mindfulpr_")
    clone_url = url.rstrip("/")
    if not clone_url.endswith(".git"):
        clone_url += ".git"
    print(f"Cloning {clone_url} ...")
    result = subprocess.run(
        ["git", "clone", "--depth", "1", clone_url, tmp_dir],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print(f"Clone failed: {result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)
    print(f"Cloned to {tmp_dir}\n")
    return tmp_dir


def _generate_report(summary: dict, findings: list, output_path: str) -> None:
    """Write a Markdown cognitive load analysis report."""
    s = summary
    lines: list[str] = []

    lines.append(f"# Cognitive Load Analysis Report: {s['repo']}")
    lines.append("")
    lines.append(f"**Generated by MindfulPR** | **Functions analyzed:** {s['total_functions']}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Overview")
    lines.append("")
    lines.append(f"| Metric | Value |")
    lines.append(f"|--------|-------|")
    lines.append(f"| Overall cognitive load score | **{s['overall_score']}/100** |")
    lines.append(f"| Total functions | {s['total_functions']} |")
    lines.append(f"| HIGH risk | {s['band_distribution']['HIGH']} ({s['band_percentages']['HIGH']}%) |")
    lines.append(f"| MEDIUM risk | {s['band_distribution']['MEDIUM']} ({s['band_percentages']['MEDIUM']}%) |")
    lines.append(f"| LOW risk | {s['band_distribution']['LOW']} ({s['band_percentages']['LOW']}%) |")
    lines.append("")
    lines.append("## Metric Averages")
    lines.append("")
    lines.append("| Metric | Average Value | Avg Points (contribution to score) |")
    lines.append("|--------|--------------|-----------------------------------|")
    ma = s["metric_averages"]
    mp = s["metric_point_averages"]
    lines.append(f"| Variables in scope | {ma['variables']} | {mp['variables_points']} / 30 |")
    lines.append(f"| Nesting depth | {ma['nesting_depth']} | {mp['nesting_points']} / 30 |")
    lines.append(f"| Cyclomatic complexity | {ma['cyclomatic_complexity']} | {mp['complexity_points']} / 25 |")
    lines.append(f"| Function length (LOC) | {ma['function_length']} | {mp['length_points']} / 15 |")
    lines.append("")

    high_funcs = s.get("top_high_load_functions", [])
    if high_funcs:
        lines.append("## Highest Cognitive Load Functions")
        lines.append("")
        lines.append("| File | Function | Score | Vars | Nesting | CC | LOC |")
        lines.append("|------|----------|-------|------|---------|-----|-----|")
        for f in high_funcs:
            lines.append(
                f"| `{f['file']}` | `{f['function']}` | **{f['score']}** "
                f"| {f['variables']} | {f['nesting']} | {f['complexity']} | {f['loc']} |"
            )
        lines.append("")

    # Top 20 overall
    lines.append("## Top 20 Functions by Cognitive Load")
    lines.append("")
    lines.append("| File | Function | Score | Band | Vars | Nesting | CC | LOC |")
    lines.append("|------|----------|-------|------|------|---------|-----|-----|")
    for f in s["all_functions"][:20]:
        lines.append(
            f"| `{f['file']}` | `{f['function']}` | {f['score']} | {f['band']} "
            f"| {f['variables']} | {f['nesting']} | {f['complexity']} | {f['loc']} |"
        )
    lines.append("")

    lines.append("## Cognitive Science Rationale")
    lines.append("")
    lines.append("- **Variables in scope** approximate working memory demand (Miller, 1956: ~7±2 items).")
    lines.append("- **Nesting depth** approximates context-switching and stack-tracking burden.")
    lines.append("- **Cyclomatic complexity** approximates decision-path tracking burden.")
    lines.append("- **Function length** approximates chunking pressure and sustained attention cost.")
    lines.append("")
    lines.append("Scores: LOW (0–33), MEDIUM (34–66), HIGH (67–100).")
    lines.append("")
    lines.append("---")
    lines.append(f"*Report generated by [MindfulPR](https://github.com/BARICISSE/mindfulPR)*")

    Path(output_path).write_text("\n".join(lines), encoding="utf-8")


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
    parser = argparse.ArgumentParser(
        description="Analyze cognitive load of Python code in a directory or GitHub repo.",
        epilog="Examples:\n"
               "  python src/analyze.py ./my-project\n"
               "  python src/analyze.py https://github.com/pallets/flask\n"
               "  python src/analyze.py https://github.com/psf/requests --top 10\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="Local directory path or GitHub repo URL (https://github.com/owner/repo)")
    parser.add_argument("--name", default=None, help="Name for this repo/project (defaults to directory or repo name)")
    parser.add_argument("--json", dest="json_path", default=None, help="Path to write JSON results")
    parser.add_argument("--top", type=int, default=20, help="Number of top functions to display (default: 20)")
    parser.add_argument("--output-dir", default="results", help="Directory to write report and JSON (default: results)")
    args = parser.parse_args()

    cloned_dir: str | None = None

    if _is_github_url(args.target):
        repo_name = args.name or _repo_name_from_url(args.target)
        cloned_dir = _clone_repo(args.target)
        directory = cloned_dir
    else:
        directory = os.path.abspath(args.target)
        repo_name = args.name or os.path.basename(directory)

    if not os.path.isdir(directory):
        print(f"Error: {directory} is not a directory", file=sys.stderr)
        sys.exit(1)

    try:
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

        # Write outputs
        os.makedirs(args.output_dir, exist_ok=True)

        json_path = args.json_path or os.path.join(args.output_dir, f"{repo_name}.json")
        with open(json_path, "w", encoding="utf-8") as fp:
            json.dump(summary, fp, indent=2)
        print(f"\nJSON results written to: {json_path}")

        report_path = os.path.join(args.output_dir, f"{repo_name}-cognitive-load-report.md")
        _generate_report(summary, findings, report_path)
        print(f"Report written to: {report_path}")

    finally:
        if cloned_dir:
            print(f"\nCleaning up cloned repo at {cloned_dir} ...")
            shutil.rmtree(cloned_dir, ignore_errors=True)
            print("Done.")


if __name__ == "__main__":
    main()
