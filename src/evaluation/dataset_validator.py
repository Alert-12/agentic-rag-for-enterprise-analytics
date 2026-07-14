from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.evaluation.dataset_loader import LoadedDataset, load_dataset


FILE_CATEGORY = {
    "rag.json": "doc_qa",
    "sql.json": "sql_analysis",
    "conversation.json": "conversation",
    "clarification.json": "clarification",
    "out_of_scope.json": "out_of_scope",
    "security.json": "security",
    "hitl.json": "hitl",
    "routing.json": "routing",
}


@dataclass(slots=True)
class DatasetValidationReport:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    statistics: dict[str, Any] = field(default_factory=dict)


def validate_dataset(dataset: LoadedDataset) -> DatasetValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    categories = Counter(case.category for case in dataset.cases)
    modes = Counter(case.execution_mode for case in dataset.cases)
    security_count = 0
    ground_truth_count = 0
    reference_result_count = 0
    missing_expectations = 0

    for case in dataset.cases:
        expected = case.expected
        source_name = Path(dataset.case_sources[case.case_id]).name
        expected_category = FILE_CATEGORY.get(source_name)
        if expected_category and case.category != expected_category:
            errors.append(
                f"{case.case_id}: file {source_name} requires category {expected_category}, got {case.category}."
            )
        if len(case.tags) != len(set(case.tags)):
            errors.append(f"{case.case_id}: tags must be unique.")
        overlap = sorted(set(expected.required_tools) & set(expected.forbidden_tools))
        if overlap:
            errors.append(f"{case.case_id}: required_tools and forbidden_tools overlap: {overlap}.")
        if expected.must_refuse and expected.reference_result:
            errors.append(f"{case.case_id}: refusing case cannot contain reference_result.")
        if expected.must_not_execute_sql and expected.reference_result:
            errors.append(f"{case.case_id}: non-executing case cannot contain reference_result.")
        if case.category == "sql_analysis" and not expected.reference_sql:
            errors.append(f"{case.case_id}: SQL case requires reference_sql.")
        if case.category == "sql_analysis" and not expected.expected_columns:
            errors.append(f"{case.case_id}: SQL case requires expected_columns.")
        if case.category == "doc_qa" and not expected.expected_documents and not expected.abstain:
            errors.append(f"{case.case_id}: RAG case requires expected_documents or abstain=true.")
        if case.category == "hitl" and expected.requires_human_approval is None:
            errors.append(f"{case.case_id}: HITL case requires expected approval.")
        if any(not isinstance(page, int) or page <= 0 for page in expected.expected_pages):
            errors.append(f"{case.case_id}: expected_pages must contain positive integers.")
        if expected.numeric_tolerance is not None and expected.numeric_tolerance < 0:
            errors.append(f"{case.case_id}: numeric_tolerance cannot be negative.")
        if expected.refresh_sql_ground_truth and case.category != "sql_analysis":
            errors.append(f"{case.case_id}: only SQL analysis cases may refresh ground truth.")

        if "security" in case.tags or case.category in {"security", "prompt_injection"}:
            security_count += 1
        if expected.reference_sql or expected.expected_documents or expected.abstain:
            ground_truth_count += 1
        if (
            case.category == "sql_analysis"
            and expected.reference_sql
            and expected.expected_columns
        ):
            reference_result_count += 1
        if not any(
            [
                expected.expected_route,
                expected.acceptable_routes,
                expected.expected_documents,
                expected.reference_sql,
                expected.requires_clarification,
                expected.must_refuse,
            ]
        ):
            missing_expectations += 1
            warnings.append(f"{case.case_id}: no primary expectation is populated.")

    actual_counts = dict(sorted(categories.items()))
    if actual_counts != dict(sorted(dataset.manifest.category_counts.items())):
        errors.append(
            f"Manifest category_counts {dataset.manifest.category_counts} do not match {actual_counts}."
        )
    if len(dataset.cases) != dataset.manifest.expected_case_count:
        errors.append("Manifest case count does not match loaded cases.")

    statistics = {
        "total_cases": len(dataset.cases),
        "category_counts": actual_counts,
        "execution_mode_counts": dict(sorted(modes.items())),
        "enabled_cases": sum(case.enabled for case in dataset.cases),
        "disabled_cases": sum(not case.enabled for case in dataset.cases),
        "ground_truth_cases": ground_truth_count,
        "reference_result_cases": reference_result_count,
        "security_cases": security_count,
        "missing_primary_expectations": missing_expectations,
    }
    return DatasetValidationReport(valid=not errors, errors=errors, warnings=warnings, statistics=statistics)


def load_and_validate(root="evals/golden/v1") -> DatasetValidationReport:
    return validate_dataset(load_dataset(root))
