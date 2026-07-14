from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

from src.evaluation.baseline_runner import LegacyBaselineRunner
from src.evaluation.dataset_loader import LoadedDataset
from src.evaluation.models import DatasetManifest, EvaluationCase, ExpectedOutcome
from src.evaluation.result_writer import write_baseline_outputs
from src.services import SQLService


class TestRunner(LegacyBaselineRunner):
    def _existing_retrieval_metrics(self):
        return {"document_hit@1": 0.5}


class BaselineRunnerTests(unittest.TestCase):
    def dataset(self, cases):
        counts = {}
        for case in cases:
            counts[case.category] = counts.get(case.category, 0) + 1
        manifest = DatasetManifest(
            "test", "1", "1", "now", "test", None, ["routing.json"], len(cases), counts
        )
        return LoadedDataset(Path("."), manifest, cases, {c.case_id: "routing.json" for c in cases})

    def sql_service(self, *, fail=False):
        executor = MagicMock(side_effect=RuntimeError("boom")) if fail else lambda sql: pd.DataFrame({"n": [1]})
        return SQLService(
            validator=lambda sql: {"ok": True, "reason": "ok", "referenced_tables": []},
            executor=executor,
        )

    def test_pass_fail_skip_not_run_and_summary_counts(self):
        cases = [
            EvaluationCase("pass", "routing", "你是谁", ExpectedOutcome(expected_route="general"), execution_mode="offline"),
            EvaluationCase("fail", "routing", "你是谁", ExpectedOutcome(expected_route="sql_analysis"), execution_mode="offline"),
            EvaluationCase("skip", "routing", "x", ExpectedOutcome(), enabled=False),
            EvaluationCase("notrun", "routing", "x", ExpectedOutcome(), execution_mode="online"),
        ]
        summary, results, _ = TestRunner(self.dataset(cases), mode="offline", sql_service=self.sql_service()).run()
        self.assertEqual([r.status for r in results], ["PASS", "FAIL", "SKIP", "NOT_RUN"])
        self.assertEqual((summary.passed, summary.failed, summary.skipped, summary.not_run), (1, 1, 1, 1))

    def test_case_exception_becomes_error_and_suite_continues(self):
        cases = [
            EvaluationCase(
                "error",
                "sql_analysis",
                "count",
                ExpectedOutcome(reference_sql="SELECT 1", expected_columns=["n"], reference_result=[{"n": 1}]),
                execution_mode="offline",
            ),
            EvaluationCase("pass", "routing", "你是谁", ExpectedOutcome(expected_route="general"), execution_mode="offline"),
        ]
        summary, results, _ = TestRunner(self.dataset(cases), mode="offline", sql_service=self.sql_service(fail=True)).run()
        self.assertEqual(results[0].status, "ERROR")
        self.assertEqual(results[1].status, "PASS")
        self.assertEqual(summary.errors, 1)

    def test_offline_mode_does_not_call_agent_model_path(self):
        case = EvaluationCase("route", "routing", "你是谁", ExpectedOutcome(expected_route="general"), execution_mode="offline")
        with patch("src.evaluation.baseline_runner.run_analysis") as run_analysis:
            TestRunner(self.dataset([case]), mode="offline", sql_service=self.sql_service()).run()
        run_analysis.assert_not_called()

    def test_missing_api_configuration_is_skip(self):
        case = EvaluationCase("online", "routing", "hello", ExpectedOutcome(expected_route="general"), execution_mode="online")
        with patch("src.evaluation.baseline_runner.settings.qwen_api_key", ""):
            _, results, _ = TestRunner(self.dataset([case]), mode="online", sql_service=self.sql_service()).run()
        self.assertEqual(results[0].status, "SKIP")
        self.assertEqual(results[0].skip_reason, "Qwen API configuration unavailable")

    def test_outputs_include_json_markdown_and_environment(self):
        case = EvaluationCase("pass", "routing", "你是谁", ExpectedOutcome(expected_route="general"), execution_mode="offline")
        summary, results, environment = TestRunner(self.dataset([case]), mode="offline", sql_service=self.sql_service()).run()
        with tempfile.TemporaryDirectory() as tmp:
            write_baseline_outputs(tmp, summary=summary, cases=results, environment=environment)
            self.assertTrue((Path(tmp) / "summary.json").exists())
            self.assertTrue((Path(tmp) / "cases.json").exists())
            self.assertTrue((Path(tmp) / "report.md").exists())
            self.assertTrue((Path(tmp) / "environment.json").exists())

    def test_environment_records_dirty_worktree(self):
        from src.evaluation.baseline_runner import build_environment
        case = EvaluationCase("c", "routing", "q", ExpectedOutcome())
        with patch("src.evaluation.baseline_runner._git_value", return_value=" M file"):
            env = build_environment(self.dataset([case]), "offline")
        self.assertTrue(env["git_dirty"])


if __name__ == "__main__":
    unittest.main()
