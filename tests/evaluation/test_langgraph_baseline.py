from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.evaluation.baseline_runner import (
    LangGraphBaselineRunner,
    LangGraphNativeBaselineRunner,
    run_langgraph_baseline,
    run_langgraph_native_baseline,
)
from src.evaluation.dataset_loader import load_dataset
from src.evaluation.parity import compare_baseline_directories


class LangGraphBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_dataset("evals/golden/v1")

    def test_target_and_case_count(self):
        summary, cases, environment = LangGraphBaselineRunner(
            self.dataset, mode="offline"
        ).run()
        self.assertEqual(summary.target, "langgraph")
        self.assertEqual(len(cases), 53)
        self.assertEqual(environment["evaluation_target"], "langgraph")
        self.assertIsNotNone(environment["langgraph_version"])
        self.assertFalse(environment["external_api_used"])

    def test_offline_parity_counts(self):
        summary, _, _ = LangGraphBaselineRunner(self.dataset, mode="offline").run()
        self.assertEqual((summary.passed, summary.failed, summary.errors), (36, 17, 0))

    def test_outputs_are_separate_and_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "candidate"
            run_langgraph_baseline(output_dir=candidate)
            comparison = compare_baseline_directories("evals/baselines/legacy_v1", candidate)
            self.assertTrue(comparison["parity"])
            self.assertEqual(comparison["case_count"], 53)
            self.assertEqual(comparison["status_differences"], [])
            self.assertFalse((Path(tmp) / "legacy_v1").exists())
            payload = json.loads((candidate / "summary.json").read_text())
            self.assertEqual(payload["target"], "langgraph")

    def test_native_target_keeps_offline_parity(self):
        summary, cases, environment = LangGraphNativeBaselineRunner(
            self.dataset, mode="offline"
        ).run()
        self.assertEqual(summary.target, "langgraph-native")
        self.assertEqual((summary.passed, summary.failed, summary.errors), (36, 17, 0))
        self.assertEqual(len(cases), 53)
        self.assertEqual(environment["evaluation_target"], "langgraph-native")
        self.assertFalse(environment["external_api_used"])

    def test_native_output_does_not_overwrite_legacy_or_skeleton(self):
        import hashlib

        protected = [
            Path("evals/baselines/legacy_v1/summary.json"),
            Path("evals/baselines/langgraph_skeleton_v1/summary.json"),
        ]
        before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in protected}
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "native"
            run_langgraph_native_baseline(output_dir=output)
            payload = json.loads((output / "summary.json").read_text())
            self.assertEqual(payload["target"], "langgraph-native")
        after = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in protected}
        self.assertEqual(before, after)

    def test_native_case_error_is_isolated(self):
        runner = LangGraphNativeBaselineRunner(self.dataset, mode="offline")
        original = runner._run_graph_probe
        failed_id = self.dataset.cases[0].case_id

        def probe(case):
            if case.case_id == failed_id:
                raise RuntimeError("probe failed")
            return original(case)

        runner._run_graph_probe = probe
        summary, cases, _ = runner.run()
        by_id = {case.case_id: case for case in cases}
        self.assertEqual(by_id[failed_id].status, "ERROR")
        self.assertEqual(summary.errors, 1)
        self.assertEqual(len(cases), 53)


if __name__ == "__main__":
    unittest.main()
