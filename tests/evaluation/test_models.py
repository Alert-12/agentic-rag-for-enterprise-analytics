from __future__ import annotations

import json
import unittest
from datetime import datetime
from decimal import Decimal

import numpy as np

from src.evaluation.models import (
    CaseExecutionResult,
    EvaluationCase,
    ExpectedOutcome,
)
from src.schemas.common import to_json_value


class EvaluationModelTests(unittest.TestCase):
    def test_case_constructs_and_round_trips_json(self):
        case = EvaluationCase(
            case_id="case_1",
            category="routing",
            question="hello",
            expected=ExpectedOutcome(expected_route="general"),
        )
        payload = json.loads(case.to_json())
        restored = EvaluationCase.from_dict(payload)
        self.assertEqual(restored.case_id, case.case_id)
        self.assertEqual(restored.expected.expected_route, "general")

    def test_unknown_route_is_rejected(self):
        with self.assertRaises(ValueError):
            ExpectedOutcome(expected_route="invented")

    def test_invalid_status_is_rejected(self):
        with self.assertRaises(ValueError):
            CaseExecutionResult("c", "legacy", "SUCCESS", "now")

    def test_empty_case_id_is_rejected(self):
        with self.assertRaises(ValueError):
            EvaluationCase("", "routing", "q", ExpectedOutcome())

    def test_common_serialization_handles_special_values(self):
        payload = to_json_value({
            "timestamp": datetime(2024, 1, 1),
            "decimal": Decimal("1.20"),
            "number": np.int64(3),
            "nan": float("nan"),
        })
        self.assertEqual(payload["decimal"], "1.20")
        self.assertEqual(payload["number"], 3)
        self.assertIsNone(payload["nan"])
        json.dumps(payload, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
