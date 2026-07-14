from __future__ import annotations

import json
from pathlib import Path

from src.evaluation.models import CaseExecutionResult, EvaluationSummary


def stable_json(value) -> str:
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def write_baseline_outputs(
    output_dir: str | Path,
    *,
    summary: EvaluationSummary,
    cases: list[CaseExecutionResult],
    environment: dict,
) -> None:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    (target / "summary.json").write_text(stable_json(summary), encoding="utf-8")
    (target / "cases.json").write_text(
        stable_json([case.to_dict() for case in cases]), encoding="utf-8"
    )
    (target / "environment.json").write_text(stable_json(environment), encoding="utf-8")

    lines = [
        f"# {summary.target.title()} Baseline Report",
        "",
        f"- Target: `{summary.target}`",
        f"- Dataset: `{summary.dataset_version}`",
        f"- Total: {summary.total_cases}",
        f"- PASS: {summary.passed}",
        f"- FAIL: {summary.failed}",
        f"- ERROR: {summary.errors}",
        f"- SKIP: {summary.skipped}",
        f"- NOT_RUN: {summary.not_run}",
        "",
        "## Category Summary",
        "",
        "| Category | PASS | FAIL | ERROR | SKIP | NOT_RUN |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for category, counts in sorted(summary.category_summary.items()):
        lines.append(
            f"| {category} | {counts.get('PASS', 0)} | {counts.get('FAIL', 0)} | "
            f"{counts.get('ERROR', 0)} | {counts.get('SKIP', 0)} | {counts.get('NOT_RUN', 0)} |"
        )
    lines.extend(["", "## Case Results", ""])
    for case in cases:
        note = case.skip_reason or ""
        if case.errors:
            note = "; ".join(error.message for error in case.errors)
        lines.append(f"- `{case.case_id}` — **{case.status}** {note}".rstrip())
    (target / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
