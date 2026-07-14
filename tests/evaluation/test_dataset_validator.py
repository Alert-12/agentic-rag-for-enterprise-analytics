from __future__ import annotations

import unittest
from pathlib import Path

from src.evaluation.dataset_loader import LoadedDataset
from src.evaluation.dataset_validator import validate_dataset
from src.evaluation.models import DatasetManifest, EvaluationCase, ExpectedOutcome


class DatasetValidatorTests(unittest.TestCase):
    def dataset(self, cases, sources=None):
        counts = {}
        for case in cases:
            counts[case.category] = counts.get(case.category, 0) + 1
        manifest = DatasetManifest(
            dataset_name="test",
            version="1",
            schema_version="1",
            created_at="now",
            description="test",
            source_fingerprint=None,
            case_files=list(set((sources or {}).values())) or ["routing.json"],
            expected_case_count=len(cases),
            category_counts=counts,
        )
        return LoadedDataset(Path("."), manifest, cases, sources or {c.case_id: "routing.json" for c in cases})

    def case(self, expected, category="routing", case_id="c"):
        return EvaluationCase(case_id, category, "question", expected)

    def test_tool_overlap_is_invalid(self):
        case = self.case(ExpectedOutcome(required_tools=["sql"], forbidden_tools=["sql"]))
        self.assertFalse(validate_dataset(self.dataset([case])).valid)

    def test_refusal_cannot_have_reference_result(self):
        case = self.case(ExpectedOutcome(must_refuse=True, reference_result=[{"x": 1}]))
        self.assertFalse(validate_dataset(self.dataset([case])).valid)

    def test_sql_case_requires_ground_truth(self):
        case = self.case(ExpectedOutcome(expected_route="sql_analysis"), "sql_analysis")
        report = validate_dataset(self.dataset([case], {"c": "sql.json"}))
        self.assertFalse(report.valid)

    def test_negative_tolerance_and_page_are_invalid(self):
        case = self.case(ExpectedOutcome(numeric_tolerance=-1, expected_pages=[0]))
        report = validate_dataset(self.dataset([case]))
        self.assertGreaterEqual(len(report.errors), 2)

    def test_statistics_are_reported(self):
        case = self.case(ExpectedOutcome(expected_route="general"))
        report = validate_dataset(self.dataset([case]))
        self.assertTrue(report.valid)
        self.assertEqual(report.statistics["total_cases"], 1)
        self.assertEqual(report.statistics["execution_mode_counts"], {"both": 1})

    def test_cli_returns_nonzero_for_invalid_dataset(self):
        from unittest.mock import patch
        from src.evaluation.cli import main
        from src.evaluation.dataset_loader import DatasetLoadError

        with patch("src.evaluation.cli.load_dataset", side_effect=DatasetLoadError("bad")):
            self.assertEqual(main(["validate-dataset"]), 1)


if __name__ == "__main__":
    unittest.main()
