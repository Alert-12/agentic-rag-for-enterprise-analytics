from __future__ import annotations

import time
from typing import Callable

import pandas as pd
import sqlglot

from src.schemas.analytics import (
    SQLExecutionRequest,
    SQLExecutionResult,
    SQLValidationResult,
    TabularResult,
)
from src.schemas.common import StructuredError, to_json_value


class SQLService:
    """Defensive SQL boundary; execution always performs validation itself."""

    def __init__(
        self,
        *,
        validator: Callable[[str], dict],
        executor: Callable[[str], pd.DataFrame],
        default_preview_limit: int = 20,
    ) -> None:
        self._validator = validator
        self._executor = executor
        self._default_preview_limit = default_preview_limit

    def validate_sql(self, sql: str) -> SQLValidationResult:
        try:
            legacy = self._validator(sql)
        except Exception as exc:
            return SQLValidationResult(
                valid=False,
                violations=["SQL validator failed."],
                reason="SQL validator failed.",
                risk_level="high",
                approval_required=True,
                warnings=[type(exc).__name__],
            )

        valid = bool(legacy.get("ok"))
        reason = str(legacy.get("reason") or "")
        normalized_sql = None
        statement_type = None
        if valid:
            try:
                parsed = sqlglot.parse_one(sql, read="duckdb")
                normalized_sql = parsed.sql(dialect="duckdb") if parsed is not None else sql.strip()
                statement_type = parsed.key.upper() if parsed is not None else "SELECT"
            except Exception:
                normalized_sql = sql.strip().rstrip(";")
                statement_type = "SELECT"
        return SQLValidationResult(
            valid=valid,
            normalized_sql=normalized_sql,
            statement_type=statement_type,
            referenced_objects=list(legacy.get("referenced_tables") or []),
            violations=[] if valid else [reason or "SQL failed sandbox checks."],
            warnings=[],
            risk_level="low" if valid else "high",
            approval_required=not valid,
            reason=reason,
        )

    def execute_readonly_sql(self, request: SQLExecutionRequest) -> SQLExecutionResult:
        # Never accept a caller-provided validation assertion. The service validates every execution.
        validation = self.validate_sql(request.sql)
        if not validation.valid:
            return SQLExecutionResult(
                ok=False,
                validation=validation,
                error=StructuredError(
                    code="SQL_VALIDATION_FAILED",
                    message=validation.reason or "SQL failed sandbox checks.",
                    stage="sql_validation",
                ),
            )

        if request.max_rows is not None and request.max_rows < 0:
            return SQLExecutionResult(
                ok=False,
                validation=validation,
                error=StructuredError(
                    code="INVALID_MAX_ROWS",
                    message="max_rows must be zero or greater.",
                    stage="sql_execution",
                ),
            )

        started = time.perf_counter()
        try:
            dataframe = self._executor(request.sql)
            elapsed_ms = (time.perf_counter() - started) * 1000
            preview_limit = request.max_rows if request.max_rows is not None else self._default_preview_limit
            data = self.convert_dataframe(dataframe, preview_limit=preview_limit)
            if request.timeout_seconds is not None:
                validation.warnings.append("timeout_seconds is reserved and is not currently enforced.")
            return SQLExecutionResult(
                ok=True,
                validation=validation,
                data=data,
                execution_time_ms=round(elapsed_ms, 3),
                internal_dataframe=dataframe,
            )
        except Exception as exc:
            return SQLExecutionResult(
                ok=False,
                validation=validation,
                execution_time_ms=round((time.perf_counter() - started) * 1000, 3),
                error=StructuredError.from_exception(
                    "SQL_EXECUTION_FAILED",
                    exc,
                    stage="sql_execution",
                    public_message=str(exc),
                ),
            )

    @staticmethod
    def convert_dataframe(dataframe: pd.DataFrame, *, preview_limit: int = 20) -> TabularResult:
        preview_limit = max(0, preview_limit)
        preview = dataframe.head(preview_limit)
        rows = []
        for record in preview.to_dict(orient="records"):
            rows.append({str(key): SQLService._convert_cell(value) for key, value in record.items()})
        return TabularResult(
            columns=[str(column) for column in dataframe.columns],
            rows=rows,
            row_count=int(len(dataframe.index)),
            truncated=len(dataframe.index) > preview_limit,
            result_ref=None,
            preview_limit=preview_limit,
        )

    @staticmethod
    def _convert_cell(value):
        try:
            missing = pd.isna(value)
            if isinstance(missing, bool) and missing:
                return None
        except (TypeError, ValueError):
            pass
        return to_json_value(value)
