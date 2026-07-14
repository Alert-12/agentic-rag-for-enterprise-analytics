from __future__ import annotations

import difflib
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.evaluation.dataset_loader import LoadedDataset, load_dataset
from src.schemas import SQLExecutionRequest
from src.services import SQLService, build_services


@dataclass(slots=True)
class GroundTruthReport:
    valid: bool
    checked_sql_cases: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source_fingerprint: str | None = None
    changes: list[str] = field(default_factory=list)


def compute_source_fingerprint(project_root: str | Path = ".") -> str:
    root = Path(project_root)
    candidates = [root / "data/processed/metadata/schema_catalog.json"]
    candidates.extend(sorted((root / "data/processed/views_parquet").glob("*.parquet")))
    candidates.extend(sorted((root / "knowledge_base/docs").glob("**/*")))
    digest = hashlib.sha256()
    included = 0
    for path in candidates:
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
        included += 1
    digest.update(f"files:{included}".encode("ascii"))
    return f"sha256:{digest.hexdigest()}"


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(expected: Any, actual: Any, tolerance: float) -> bool:
    if _is_number(expected) and _is_number(actual):
        if isinstance(expected, float) and math.isnan(expected):
            return isinstance(actual, float) and math.isnan(actual)
        return math.isclose(float(expected), float(actual), rel_tol=tolerance, abs_tol=tolerance)
    return expected == actual


def compare_rows(
    expected: list[dict[str, Any]],
    actual: list[dict[str, Any]],
    *,
    numeric_tolerance: float = 0.0,
    order_sensitive: bool = True,
) -> tuple[bool, str | None]:
    if len(expected) != len(actual):
        return False, f"row count differs: expected {len(expected)}, actual {len(actual)}"

    def row_key(row: dict[str, Any]) -> str:
        return json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)

    expected_rows = expected if order_sensitive else sorted(expected, key=row_key)
    actual_rows = actual if order_sensitive else sorted(actual, key=row_key)
    for index, (expected_row, actual_row) in enumerate(zip(expected_rows, actual_rows)):
        if set(expected_row) != set(actual_row):
            return False, f"row {index} keys differ"
        for key in expected_row:
            if not _values_equal(expected_row[key], actual_row[key], numeric_tolerance):
                return (
                    False,
                    f"row {index} field {key} differs: expected {expected_row[key]!r}, actual {actual_row[key]!r}",
                )
    return True, None


def verify_ground_truth(
    dataset: LoadedDataset | None = None,
    *,
    sql_service: SQLService | None = None,
    project_root: str | Path = ".",
) -> GroundTruthReport:
    dataset = dataset or load_dataset()
    sql_service = sql_service or build_services().sql
    fingerprint = compute_source_fingerprint(project_root)
    errors: list[str] = []
    checked = 0

    if dataset.manifest.source_fingerprint != fingerprint:
        errors.append(
            "source fingerprint differs: "
            f"manifest={dataset.manifest.source_fingerprint}, actual={fingerprint}"
        )

    for case in dataset.cases:
        expected = case.expected
        for document in expected.expected_documents:
            if not (Path(project_root) / "knowledge_base/docs" / Path(document).name).is_file():
                errors.append(f"{case.case_id}: expected document does not exist: {document}")
        try:
            rendered_case = json.dumps(
                case.to_dict(), ensure_ascii=False, sort_keys=True, allow_nan=False
            )
            json.loads(rendered_case)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{case.case_id}: case is not stable JSON: {exc}")
        if not expected.reference_sql:
            continue
        validation = sql_service.validate_sql(expected.reference_sql)
        if expected.must_not_execute_sql:
            if validation.valid:
                errors.append(f"{case.case_id}: SQL expected to be rejected but validation passed.")
            continue
        if case.category != "sql_analysis":
            continue
        checked += 1
        if not validation.valid:
            errors.append(f"{case.case_id}: reference SQL is unsafe: {validation.reason}")
            continue
        execution = sql_service.execute_readonly_sql(
            SQLExecutionRequest(sql=expected.reference_sql, max_rows=10_000)
        )
        if not execution.ok or execution.data is None:
            message = execution.error.message if execution.error else "unknown execution error"
            errors.append(f"{case.case_id}: reference SQL execution failed: {message}")
            continue
        if execution.data.columns != expected.expected_columns:
            errors.append(
                f"{case.case_id}: columns differ: expected {expected.expected_columns}, "
                f"actual {execution.data.columns}"
            )
        rows_match, reason = compare_rows(
            expected.reference_result,
            execution.data.rows,
            numeric_tolerance=expected.numeric_tolerance or 0.0,
            order_sensitive=expected.order_sensitive,
        )
        if not rows_match:
            errors.append(f"{case.case_id}: reference result differs: {reason}")
        try:
            json.dumps(expected.reference_result, ensure_ascii=False, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            errors.append(f"{case.case_id}: reference result is not stable JSON: {exc}")

    return GroundTruthReport(
        valid=not errors,
        checked_sql_cases=checked,
        errors=errors,
        source_fingerprint=fingerprint,
    )


def refresh_sql_ground_truth(
    root: str | Path = "evals/golden/v1",
    *,
    write: bool = False,
    sql_service: SQLService | None = None,
    project_root: str | Path = ".",
) -> GroundTruthReport:
    dataset = load_dataset(root)
    sql_service = sql_service or build_services().sql
    changes: list[str] = []
    errors: list[str] = []
    updated_by_file: dict[str, list[dict[str, Any]]] = {}

    for relative in dataset.manifest.case_files:
        path = dataset.root / relative
        updated_by_file[relative] = json.loads(path.read_text(encoding="utf-8"))

    case_locations: dict[str, tuple[str, int]] = {}
    for relative, rows in updated_by_file.items():
        for index, row in enumerate(rows):
            case_locations[row["case_id"]] = (relative, index)

    checked = 0
    for case in dataset.cases:
        expected = case.expected
        if case.category != "sql_analysis" or not expected.refresh_sql_ground_truth:
            continue
        checked += 1
        validation = sql_service.validate_sql(expected.reference_sql or "")
        if not validation.valid:
            errors.append(f"{case.case_id}: reference SQL is unsafe: {validation.reason}")
            continue
        execution = sql_service.execute_readonly_sql(
            SQLExecutionRequest(sql=expected.reference_sql or "", max_rows=10_000)
        )
        if not execution.ok or execution.data is None:
            message = execution.error.message if execution.error else "unknown execution error"
            errors.append(f"{case.case_id}: execution failed: {message}")
            continue
        relative, index = case_locations[case.case_id]
        raw_expected = updated_by_file[relative][index]["expected"]
        before = json.dumps(
            {"expected_columns": raw_expected.get("expected_columns"), "reference_result": raw_expected.get("reference_result")},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        raw_expected["expected_columns"] = execution.data.columns
        raw_expected["reference_result"] = execution.data.rows
        after = json.dumps(
            {"expected_columns": execution.data.columns, "reference_result": execution.data.rows},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        if before != after:
            changes.append(
                "\n".join(
                    difflib.unified_diff(
                        before.splitlines(),
                        after.splitlines(),
                        fromfile=f"{case.case_id}:stored",
                        tofile=f"{case.case_id}:executed",
                        lineterm="",
                    )
                )
            )

    fingerprint = compute_source_fingerprint(project_root)
    if write and not errors:
        for relative, rows in updated_by_file.items():
            path = dataset.root / relative
            path.write_text(
                json.dumps(rows, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        manifest_path = dataset.root / "manifest.json"
        manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_raw["source_fingerprint"] = fingerprint
        manifest_path.write_text(
            json.dumps(manifest_raw, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    return GroundTruthReport(
        valid=not errors,
        checked_sql_cases=checked,
        errors=errors,
        source_fingerprint=fingerprint,
        changes=changes,
    )
