from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.evaluation.ground_truth import compare_rows, compute_source_fingerprint
from src.services import build_services


class GroundTruthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = build_services().sql

    def test_safe_and_dangerous_sql(self):
        self.assertTrue(self.sql.validate_sql("SELECT COUNT(*) FROM fact_orders").valid)
        self.assertFalse(self.sql.validate_sql("DELETE FROM fact_orders").valid)

    def test_multiple_statements_are_rejected(self):
        self.assertFalse(
            self.sql.validate_sql("SELECT * FROM fact_orders; SELECT * FROM fact_orders").valid
        )

    def test_column_or_value_difference_is_detected(self):
        matched, _ = compare_rows([{"a": 1}], [{"b": 1}])
        self.assertFalse(matched)

    def test_numeric_tolerance(self):
        self.assertTrue(compare_rows([{"x": 1.0}], [{"x": 1.001}], numeric_tolerance=0.01)[0])
        self.assertFalse(compare_rows([{"x": 1.0}], [{"x": 1.1}], numeric_tolerance=0.01)[0])

    def test_order_sensitive_and_insensitive(self):
        expected = [{"x": 1}, {"x": 2}]
        actual = list(reversed(expected))
        self.assertFalse(compare_rows(expected, actual, order_sensitive=True)[0])
        self.assertTrue(compare_rows(expected, actual, order_sensitive=False)[0])

    def test_empty_nan_and_date_like_results(self):
        self.assertTrue(compare_rows([], [])[0])
        self.assertTrue(compare_rows([{"x": float("nan")}], [{"x": float("nan")}])[0])
        self.assertTrue(compare_rows([{"d": "2024-01-01"}], [{"d": "2024-01-01"}])[0])

    def test_source_fingerprint_changes_with_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "knowledge_base/docs/a.md"
            path.parent.mkdir(parents=True)
            path.write_text("a", encoding="utf-8")
            first = compute_source_fingerprint(root)
            path.write_text("b", encoding="utf-8")
            second = compute_source_fingerprint(root)
            self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
