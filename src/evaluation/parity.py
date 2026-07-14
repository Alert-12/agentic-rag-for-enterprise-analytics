from __future__ import annotations

import json
from pathlib import Path


def compare_baseline_directories(legacy_dir: str | Path, candidate_dir: str | Path) -> dict:
    legacy_path = Path(legacy_dir)
    candidate_path = Path(candidate_dir)
    legacy_summary = json.loads((legacy_path / "summary.json").read_text(encoding="utf-8"))
    candidate_summary = json.loads((candidate_path / "summary.json").read_text(encoding="utf-8"))
    legacy_cases = {
        row["case_id"]: row for row in json.loads((legacy_path / "cases.json").read_text(encoding="utf-8"))
    }
    candidate_cases = {
        row["case_id"]: row for row in json.loads((candidate_path / "cases.json").read_text(encoding="utf-8"))
    }
    all_ids = sorted(set(legacy_cases) | set(candidate_cases))
    differences = [
        {
            "case_id": case_id,
            "legacy": legacy_cases.get(case_id, {}).get("status", "MISSING"),
            "candidate": candidate_cases.get(case_id, {}).get("status", "MISSING"),
        }
        for case_id in all_ids
        if legacy_cases.get(case_id, {}).get("status")
        != candidate_cases.get(case_id, {}).get("status")
    ]
    return {
        "legacy_target": legacy_summary.get("target"),
        "candidate_target": candidate_summary.get("target"),
        "case_count": len(all_ids),
        "status_differences": differences,
        "parity": not differences and set(legacy_cases) == set(candidate_cases),
    }
