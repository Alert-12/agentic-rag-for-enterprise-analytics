from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from src.evaluation.models import DatasetManifest, EvaluationCase


DEFAULT_DATASET_ROOT = Path("evals/golden/v1")


class DatasetLoadError(ValueError):
    pass


@dataclass(slots=True)
class LoadedDataset:
    root: Path
    manifest: DatasetManifest
    cases: list[EvaluationCase]
    case_sources: dict[str, str]


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DatasetLoadError(f"Dataset file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DatasetLoadError(f"Invalid JSON in {path}: {exc}") from exc


def _safe_case_path(root: Path, relative: str) -> Path:
    if not relative or Path(relative).is_absolute():
        raise DatasetLoadError(f"Case file must be relative to dataset root: {relative}")
    resolved_root = root.resolve()
    candidate = (root / relative).resolve()
    if candidate != resolved_root and resolved_root not in candidate.parents:
        raise DatasetLoadError(f"Case file escapes dataset root: {relative}")
    return candidate


def load_dataset(root: str | Path = DEFAULT_DATASET_ROOT) -> LoadedDataset:
    root_path = Path(root)
    manifest_data = _read_json(root_path / "manifest.json")
    try:
        manifest = DatasetManifest.from_dict(manifest_data)
    except (TypeError, ValueError) as exc:
        raise DatasetLoadError(f"Invalid manifest: {exc}") from exc

    cases: list[EvaluationCase] = []
    sources: dict[str, str] = {}
    for relative in manifest.case_files:
        case_path = _safe_case_path(root_path, relative)
        rows = _read_json(case_path)
        if not isinstance(rows, list):
            raise DatasetLoadError(f"Case file must contain a JSON list: {relative}")
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise DatasetLoadError(f"Case {relative}[{index}] must be an object.")
            if "status" in row:
                raise DatasetLoadError(f"Golden case must not contain status: {relative}[{index}]")
            try:
                case = EvaluationCase.from_dict(row)
            except (TypeError, ValueError) as exc:
                raise DatasetLoadError(f"Invalid case {relative}[{index}]: {exc}") from exc
            if case.case_id in sources:
                raise DatasetLoadError(
                    f"Duplicate case_id {case.case_id} in {sources[case.case_id]} and {relative}"
                )
            cases.append(case)
            sources[case.case_id] = relative

    if len(cases) != manifest.expected_case_count:
        raise DatasetLoadError(
            f"Manifest expected {manifest.expected_case_count} cases but loaded {len(cases)}."
        )
    return LoadedDataset(root=root_path, manifest=manifest, cases=cases, case_sources=sources)
