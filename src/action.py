from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .github_client import COMMENT_MARKER, GitHubClient
from .js_parser import is_js_available, parse_js_functions
from .metrics import FunctionFinding, aggregate_score, rank_findings, score_function
from .parser import FunctionMetrics, parse_python_functions
from .suggestions import deterministic_suggestions

SUPPORTED_EXTENSIONS = {".py", ".js", ".mjs", ".cjs"}

# Thresholds: (green_max, yellow_max) — above yellow_max is red
_THRESHOLDS = {
    "vars": (5, 7),
    "nesting": (2, 3),
    "cc": (5, 10),
    "loc": (20, 40),
}


def _badge(label: str, value: int, key: str) -> str:
    green_max, yellow_max = _THRESHOLDS[key]
    if value <= green_max:
        color = "brightgreen"
    elif value <= yellow_max:
        color = "yellow"
    else:
        color = "red"
    return f"![{label}](https://img.shields.io/badge/{label}-{value}-{color})"


def _score_badge(score: int) -> str:
    if score <= 33:
        color = "brightgreen"
    elif score <= 66:
        color = "yellow"
    else:
        color = "red"
    return f"![score](https://img.shields.io/badge/score-{score}%2F100-{color})"


def _band_badge(band: str) -> str:
    colors = {"LOW": "brightgreen", "MEDIUM": "yellow", "HIGH": "red"}
    return f"![band](https://img.shields.io/badge/{band}-{colors.get(band, 'lightgrey')})"


@dataclass(frozen=True)
class PullRequestContext:
    number: int
    head_sha: str


def main() -> None:
    token = _required_env("GITHUB_TOKEN")
    repository = _required_env("GITHUB_REPOSITORY")
    event_path = _required_env("GITHUB_EVENT_PATH")
    api_url = os.getenv("GITHUB_API_URL", "https://api.github.com")

    payload = _load_json(event_path)
    pr_context = _extract_pr_context(payload)
    if pr_context is None:
        print("MindfulPR: no pull_request payload found, skipping.")
        return

    client = GitHubClient(token=token, repository=repository, api_url=api_url)
    findings = analyze_pull_request(client=client, pr_context=pr_context)
    comment_body = build_summary_comment(findings)
    client.upsert_pr_comment(pr_context.number, comment_body)

    print(f"MindfulPR: analyzed {len(findings)} functions and posted summary comment.")


def analyze_pull_request(client: GitHubClient, pr_context: PullRequestContext) -> list[FunctionFinding]:
    findings: list[FunctionFinding] = []

    files = client.list_pull_request_files(pr_context.number)
    for changed_file in files:
        path = changed_file.get("filename", "")
        status = changed_file.get("status", "")
        ext = os.path.splitext(path)[1]
        if ext not in SUPPORTED_EXTENSIONS:
            continue
        if status == "removed":
            continue

        source = client.get_file_content(path, pr_context.head_sha)
        if not source.strip():
            continue

        for function_metrics in _parse_file(source, path, ext):
            breakdown = score_function(function_metrics)
            findings.append(FunctionFinding(metrics=function_metrics, breakdown=breakdown))

    return rank_findings(findings)


def build_summary_comment(findings: list[FunctionFinding]) -> str:
    overall_score = aggregate_score([finding.breakdown for finding in findings])
    risk_counts = {
        "HIGH": sum(1 for finding in findings if finding.breakdown.band == "HIGH"),
        "MEDIUM": sum(1 for finding in findings if finding.breakdown.band == "MEDIUM"),
        "LOW": sum(1 for finding in findings if finding.breakdown.band == "LOW"),
    }

    lines = [
        COMMENT_MARKER,
        "## MindfulPR Cognitive Load Summary",
        "",
        f"- Overall cognitive load score: {_score_badge(overall_score)}",
        f"- Functions analyzed: **{len(findings)}**",
        f"- Risk bands: {_band_badge('HIGH')} **{risk_counts['HIGH']}** | {_band_badge('MEDIUM')} **{risk_counts['MEDIUM']}** | {_band_badge('LOW')} **{risk_counts['LOW']}**",
        "",
        "This report maps code structure to likely review effort using working-memory and cognitive-load signals.",
        "",
    ]

    if not findings:
        lines.extend(
            [
                "No Python or JavaScript functions were detected in this pull request.",
            ]
        )
        return "\n".join(lines)

    lines.extend(
        [
            "### Highest Load Functions",
            "",
            "| File | Function | Score | Vars | Nesting | Complexity | LOC | Band |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for finding in findings[:10]:
        metrics = finding.metrics
        breakdown = finding.breakdown
        lines.append(
            f"| `{metrics.file_path}` "
            f"| `{metrics.qualified_name}` "
            f"| {_score_badge(breakdown.score)} "
            f"| {_badge('vars', metrics.variable_count, 'vars')} "
            f"| {_badge('nesting', metrics.max_nesting_depth, 'nesting')} "
            f"| {_badge('CC', metrics.cyclomatic_complexity, 'cc')} "
            f"| {_badge('LOC', metrics.loc, 'loc')} "
            f"| {_band_badge(breakdown.band)} |"
        )

    high_load = [finding for finding in findings if finding.breakdown.band == "HIGH"]
    if high_load:
        lines.extend(["", "### Suggested Refactors for Highest Load Functions", ""])
        for finding in high_load[:3]:
            suggestions = deterministic_suggestions(finding.metrics)
            lines.append(
                f"- `{finding.metrics.qualified_name}` in `{finding.metrics.file_path}`: {suggestions[0]}"
            )

    lines.extend(
        [
            "",
            "### Metric Rationale",
            "",
            "- **Variables in scope** approximate working memory demand during review.",
            "- **Nesting depth** approximates context-switching and stack-tracking burden.",
            "- **Cyclomatic complexity** approximates decision-path tracking burden.",
            "- **Function length** approximates chunking pressure and sustained attention cost.",
        ]
    )

    return "\n".join(lines)


def _extract_pr_context(payload: dict) -> PullRequestContext | None:
    pull_request = payload.get("pull_request")
    if not isinstance(pull_request, dict):
        return None

    number = pull_request.get("number") or payload.get("number")
    head = pull_request.get("head", {})
    head_sha = head.get("sha")

    if number is None or not head_sha:
        return None

    return PullRequestContext(number=int(number), head_sha=str(head_sha))


def _load_json(file_path: str) -> dict:
    with open(file_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _parse_file(source: str, path: str, ext: str) -> list:
    if ext == ".py":
        try:
            return parse_python_functions(source, file_path=path)
        except SyntaxError:
            return []
    if ext in (".js", ".mjs", ".cjs") and is_js_available():
        return parse_js_functions(source, file_path=path)
    return []


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Required environment variable missing: {name}")
    return value


if __name__ == "__main__":
    main()
