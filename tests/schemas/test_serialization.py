from __future__ import annotations

import json
import unittest
from decimal import Decimal

import pandas as pd

from src.adapters import to_serializable_result
from src.schemas import StructuredError


class SerializationTests(unittest.TestCase):
    def test_structured_error_has_no_exception_object(self):
        error = StructuredError.from_exception(
            "FAILED",
            RuntimeError("failed at /Users/hao/private.txt api_key=secret-value"),
            stage="test",
        )
        payload = error.to_dict()
        self.assertEqual(payload["details"], {"exception_type": "RuntimeError"})
        self.assertNotIn("/Users/hao", payload["message"])
        self.assertNotIn("secret-value", payload["message"])
        json.dumps(payload)

    def test_legacy_result_adapter_converts_dataframe_and_paths(self):
        internal = {
            "results_df": pd.DataFrame({
                "when": [pd.Timestamp("2024-01-01")],
                "amount": [Decimal("1.20")],
                "missing": [float("nan")],
            }),
            "chart": {"path": "/Users/hao/private/chart.html"},
            "summary": "x" * 100,
        }
        serializable = to_serializable_result(internal, preview_limit=1, max_text_length=20)
        self.assertEqual(serializable["results_df"]["row_count"], 1)
        self.assertEqual(serializable["chart"]["path"], "local://chart.html")
        self.assertNotIn("/Users/hao", json.dumps(serializable))
        self.assertLessEqual(len(serializable["summary"]), 20)
        json.dumps(serializable, allow_nan=False)
        self.assertIsInstance(internal["results_df"], pd.DataFrame)

    def test_empty_dataframe_and_long_text_are_stable(self):
        payload = to_serializable_result(
            {"results_df": pd.DataFrame(columns=["a"]), "memory_context": "z" * 5000},
            max_text_length=100,
        )
        self.assertEqual(payload["results_df"]["rows"], [])
        self.assertEqual(payload["results_df"]["row_count"], 0)
        self.assertEqual(len(payload["memory_context"]), 100)


if __name__ == "__main__":
    unittest.main()
