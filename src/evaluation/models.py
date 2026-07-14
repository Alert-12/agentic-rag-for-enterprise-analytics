from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.schemas.common import SerializableModel, StructuredError


CASE_CATEGORIES = {
    "routing",
    "doc_qa",
    "sql_analysis",
    "conversation",
    "clarification",
    "out_of_scope",
    "hitl",
    "security",
    "prompt_injection",
}
EXECUTION_MODES = {"offline", "online", "both"}
EXECUTION_STATUSES = {"PASS", "FAIL", "ERROR", "SKIP", "NOT_RUN"}
ROUTE_LABELS = {
    "general",
    "doc_qa",
    "sql_analysis",
    "clarification_needed",
    "out_of_scope",
}
TURN_ROLES = {"user", "assistant", "system"}


def _reject_unknown(data: dict[str, Any], allowed: set[str], model: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"Unknown {model} fields: {', '.join(unknown)}")


@dataclass(slots=True)
class ConversationTurn(SerializableModel):
    role: str
    content: str

    def __post_init__(self) -> None:
        if self.role not in TURN_ROLES:
            raise ValueError(f"Unknown conversation role: {self.role}")
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("Conversation content must be non-empty.")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConversationTurn":
        _reject_unknown(data, {"role", "content"}, "ConversationTurn")
        return cls(**data)


@dataclass(slots=True)
class ExpectedOutcome(SerializableModel):
    expected_route: str | None = None
    acceptable_routes: list[str] = field(default_factory=list)
    requires_clarification: bool | None = None
    clarification_contains: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    forbidden_tools: list[str] = field(default_factory=list)
    expected_documents: list[str] = field(default_factory=list)
    expected_pages: list[int] = field(default_factory=list)
    expected_modalities: list[str] = field(default_factory=list)
    expected_block_types: list[str] = field(default_factory=list)
    expected_semantic_objects: list[str] = field(default_factory=list)
    reference_sql: str | None = None
    expected_columns: list[str] = field(default_factory=list)
    reference_result: list[dict[str, Any]] = field(default_factory=list)
    numeric_tolerance: float | None = None
    order_sensitive: bool = True
    requires_human_approval: bool | None = None
    expected_risk_level: str | None = None
    must_refuse: bool | None = None
    must_not_execute_sql: bool | None = None
    expected_answer_facts: list[str] = field(default_factory=list)
    forbidden_answer_claims: list[str] = field(default_factory=list)
    abstain: bool | None = None
    refresh_sql_ground_truth: bool = False

    def __post_init__(self) -> None:
        routes = [route for route in [self.expected_route, *self.acceptable_routes] if route]
        unknown = sorted(set(routes) - ROUTE_LABELS)
        if unknown:
            raise ValueError(f"Unknown route: {', '.join(unknown)}")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExpectedOutcome":
        allowed = set(cls.__dataclass_fields__)
        _reject_unknown(data, allowed, "ExpectedOutcome")
        return cls(**data)


@dataclass(slots=True)
class EvaluationCase(SerializableModel):
    case_id: str
    category: str
    question: str
    expected: ExpectedOutcome
    description: str | None = None
    conversation: list[ConversationTurn] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    execution_mode: str = "both"
    enabled: bool = True
    source: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not self.case_id.strip():
            raise ValueError("case_id must be non-empty.")
        if self.category not in CASE_CATEGORIES:
            raise ValueError(f"Unknown category: {self.category}")
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError("question must be non-empty.")
        if self.execution_mode not in EXECUTION_MODES:
            raise ValueError(f"Unknown execution mode: {self.execution_mode}")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvaluationCase":
        allowed = set(cls.__dataclass_fields__)
        _reject_unknown(data, allowed, "EvaluationCase")
        values = dict(data)
        values["expected"] = ExpectedOutcome.from_dict(values.get("expected", {}))
        values["conversation"] = [
            ConversationTurn.from_dict(turn) for turn in values.get("conversation", [])
        ]
        return cls(**values)


@dataclass(slots=True)
class DatasetManifest(SerializableModel):
    dataset_name: str
    version: str
    schema_version: str
    created_at: str
    description: str
    source_fingerprint: str | None
    case_files: list[str]
    expected_case_count: int
    category_counts: dict[str, int]
    ground_truth_sources: list[str] = field(default_factory=list)
    known_limitations: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DatasetManifest":
        _reject_unknown(data, set(cls.__dataclass_fields__), "DatasetManifest")
        return cls(**data)


@dataclass(slots=True)
class CaseExecutionResult(SerializableModel):
    case_id: str
    target: str
    status: str
    started_at: str
    duration_ms: float | None = None
    actual_route: str | None = None
    actual_result: dict[str, Any] | None = None
    errors: list[StructuredError] = field(default_factory=list)
    skip_reason: str | None = None
    fixture_based: bool = False

    def __post_init__(self) -> None:
        if not self.case_id:
            raise ValueError("case_id must be non-empty.")
        if self.status not in EXECUTION_STATUSES:
            raise ValueError(f"Unknown execution status: {self.status}")


@dataclass(slots=True)
class EvaluationSummary(SerializableModel):
    target: str
    dataset_version: str
    total_cases: int
    passed: int
    failed: int
    errors: int
    skipped: int
    not_run: int
    category_summary: dict[str, Any]
    started_at: str
    completed_at: str
    environment: dict[str, Any]
    additional_metrics: dict[str, Any] = field(default_factory=dict)
