from __future__ import annotations

import argparse
import json
import sys

from src.evaluation.baseline_runner import (
    run_langgraph_baseline,
    run_langgraph_native_baseline,
    run_legacy_baseline,
)
from src.evaluation.dataset_loader import DatasetLoadError, load_dataset
from src.evaluation.dataset_validator import validate_dataset
from src.evaluation.ground_truth import refresh_sql_ground_truth, verify_ground_truth


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Enterprise Analytics Copilot evaluation data tools.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate-dataset")
    validate.add_argument("--dataset", default="evals/golden/v1")

    refresh = subparsers.add_parser("refresh-sql-ground-truth")
    refresh.add_argument("--dataset", default="evals/golden/v1")
    refresh.add_argument("--write", action="store_true", help="Write changes; default is dry-run.")

    verify = subparsers.add_parser("verify-ground-truth")
    verify.add_argument("--dataset", default="evals/golden/v1")

    baseline = subparsers.add_parser("run-baseline")
    baseline.add_argument("--dataset", default="evals/golden/v1")
    baseline.add_argument(
        "--target", choices=["legacy", "langgraph", "langgraph-native"], default="legacy"
    )
    baseline.add_argument("--mode", choices=["offline", "online"], default="offline")
    baseline.add_argument("--output")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "validate-dataset":
            report = validate_dataset(load_dataset(args.dataset))
            print(json.dumps({
                "valid": report.valid,
                "errors": report.errors,
                "warnings": report.warnings,
                "statistics": report.statistics,
            }, ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if report.valid else 1

        if args.command == "refresh-sql-ground-truth":
            report = refresh_sql_ground_truth(args.dataset, write=args.write)
            for change in report.changes:
                print(change)
            print(json.dumps({
                "valid": report.valid,
                "write": args.write,
                "checked_sql_cases": report.checked_sql_cases,
                "change_count": len(report.changes),
                "errors": report.errors,
                "source_fingerprint": report.source_fingerprint,
            }, ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if report.valid else 1

        if args.command == "verify-ground-truth":
            report = verify_ground_truth(load_dataset(args.dataset))
            print(json.dumps({
                "valid": report.valid,
                "checked_sql_cases": report.checked_sql_cases,
                "errors": report.errors,
                "warnings": report.warnings,
                "source_fingerprint": report.source_fingerprint,
            }, ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if report.valid else 1

        if args.command == "run-baseline":
            runners = {
                "legacy": run_legacy_baseline,
                "langgraph": run_langgraph_baseline,
                "langgraph-native": run_langgraph_native_baseline,
            }
            outputs = {
                "legacy": "evals/baselines/legacy_v1",
                "langgraph": "evals/baselines/langgraph_skeleton_v1",
                "langgraph-native": "evals/baselines/langgraph_native_v1",
            }
            runner = runners[args.target]
            default_output = outputs[args.target]
            summary = runner(
                root=args.dataset,
                mode=args.mode,
                output_dir=args.output or default_output,
            )
            print(json.dumps(summary.to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if summary.errors == 0 else 1
    except DatasetLoadError as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
