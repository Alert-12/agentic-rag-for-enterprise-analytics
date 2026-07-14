from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.schemas.common import SerializableModel, StructuredError


@dataclass(slots=True)
class SQLValidationResult(SerializableModel):
    valid: bool
    normalized_sql: str | None = None
    statement_type: str | None = None
    referenced_objects: list[str] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    risk_level: str = "high"
    approval_required: bool = False
    reason: str = ""

    def to_legacy_dict(self) -> dict[str, Any]:
        result = {"ok": self.valid, "reason": self.reason}
        if self.valid:
            result["referenced_tables"] = list(self.referenced_objects)
        return result


@dataclass(slots=True)
class SQLExecutionRequest(SerializableModel):
    sql: str
    max_rows: int | None = None
    timeout_seconds: float | None = None


@dataclass(slots=True)
class TabularResult(SerializableModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    result_ref: str | None
    preview_limit: int


@dataclass(slots=True)
class SQLExecutionResult(SerializableModel):
    ok: bool
    validation: SQLValidationResult
    data: TabularResult | None = None
    execution_time_ms: float | None = None
    error: StructuredError | None = None
    internal_dataframe: Any = field(default=None, repr=False, metadata={"serialize": False})
