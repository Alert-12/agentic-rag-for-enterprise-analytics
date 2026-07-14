from __future__ import annotations

import json
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

from src.schemas import SQLExecutionRequest
from src.services import SQLService
from src.sql import sandbox


class SQLServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = SQLService(validator=sandbox.lint_sql, executor=lambda sql: pd.DataFrame())

    def test_rejects_mutations_ddl_multiple_statements_external_and_unknown_objects(self):
        unsafe = [
            "INSERT INTO fact_orders VALUES (1)",
            "UPDATE fact_orders SET order_id = 'x'",
            "DELETE FROM fact_orders",
            "DROP TABLE fact_orders",
            "SELECT * FROM fact_orders; SELECT * FROM fact_orders",
            "SELECT * FROM read_csv_auto('/etc/passwd')",
            "SELECT * FROM secret_table",
        ]
        for sql in unsafe:
            with self.subTest(sql=sql):
                self.assertFalse(self.service.validate_sql(sql).valid)

    def test_allows_single_select_and_cte(self):
        result = self.service.validate_sql(
            "WITH totals AS (SELECT COUNT(*) AS n FROM fact_orders) SELECT n FROM totals"
        )
        self.assertTrue(result.valid)
        self.assertEqual(result.statement_type, "SELECT")
        self.assertEqual(result.referenced_objects, ["fact_orders"])

    def test_execute_always_calls_validator_and_blocks_executor(self):
        validator = MagicMock(return_value={"ok": False, "reason": "blocked"})
        executor = MagicMock()
        service = SQLService(validator=validator, executor=executor)

        result = service.execute_readonly_sql(SQLExecutionRequest("SELECT 1"))

        validator.assert_called_once_with("SELECT 1")
        executor.assert_not_called()
        self.assertFalse(result.ok)

    def test_execution_error_is_structured(self):
        service = SQLService(
            validator=lambda sql: {"ok": True, "reason": "ok", "referenced_tables": []},
            executor=MagicMock(side_effect=RuntimeError("binder failed")),
        )
        result = service.execute_readonly_sql(SQLExecutionRequest("SELECT 1"))
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "SQL_EXECUTION_FAILED")

    def test_dataframe_conversion_handles_non_json_native_values(self):
        dataframe = pd.DataFrame({
            "timestamp": [pd.Timestamp("2024-01-02T03:04:05")],
            "decimal": [Decimal("12.34")],
            "number": [np.int64(7)],
            "missing": [np.nan],
            "nat": [pd.NaT],
            "date": [date(2024, 1, 2)],
        })
        tabular = SQLService.convert_dataframe(dataframe, preview_limit=1)
        payload = tabular.to_dict()
        self.assertEqual(payload["rows"][0]["decimal"], "12.34")
        self.assertEqual(payload["rows"][0]["number"], 7)
        self.assertIsNone(payload["rows"][0]["missing"])
        self.assertIsNone(payload["rows"][0]["nat"])
        json.dumps(payload, allow_nan=False)

    def test_preview_truncation_preserves_internal_dataframe(self):
        dataframe = pd.DataFrame({"n": [1, 2, 3]})
        service = SQLService(
            validator=lambda sql: {"ok": True, "reason": "ok", "referenced_tables": []},
            executor=lambda sql: dataframe,
        )
        result = service.execute_readonly_sql(SQLExecutionRequest("SELECT 1", max_rows=2))
        self.assertTrue(result.ok)
        self.assertEqual(result.data.row_count, 3)
        self.assertTrue(result.data.truncated)
        self.assertIs(result.internal_dataframe, dataframe)
        self.assertNotIn("internal_dataframe", result.to_dict())

    def test_default_executor_requests_read_only_connection(self):
        connection = MagicMock()
        connection.execute.return_value.fetchdf.return_value = pd.DataFrame({"n": [1]})
        with patch("src.sql.sandbox.get_connection", return_value=connection) as get_connection:
            service = SQLService(
                validator=lambda sql: {"ok": True, "reason": "ok", "referenced_tables": []},
                executor=sandbox.run_sql,
            )
            result = service.execute_readonly_sql(SQLExecutionRequest("SELECT 1"))

        self.assertTrue(result.ok)
        get_connection.assert_called_once_with(read_only=True)
        connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
