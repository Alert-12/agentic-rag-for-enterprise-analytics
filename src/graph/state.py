from __future__ import annotations

import json
from typing import Any, TypedDict
from uuid import uuid4

from src.graph.constants import (
    MAX_CONVERSATION_CONTENT,
    MAX_CONVERSATION_CONTEXT,
    MAX_CONVERSATION_TURNS,
)
from src.schemas.common import to_json_value, truncate_text


class AnalyticsGraphState(TypedDict, total=False):
    state_version: str
    run_id: str
    thread_id: str | None
    question: str
    normalized_question: str
    conversation_context: list[dict[str, str]]
    route: str | None
    route_confidence: float | None
    route_decision: dict[str, Any]
    current_stage: str
    next_stage: str | None
    doc_hits: list[dict[str, Any]]
    document_query: str
    retrieval_method: str | None
    retrieval_fallback_used: bool
    retrieval_status: str | None
    business_rule_hits: list[dict[str, Any]]
    schema_hits: list[dict[str, Any]]
    sql: str | None
    sql_validation: dict[str, Any] | None
    sql_result_preview: dict[str, Any] | None
    sql_execution: dict[str, Any] | None
    sql_repair_count: int
    sql_repair: dict[str, Any] | None
    sql_risk: dict[str, Any] | None
    approval_required: bool
    approval_status: str | None
    summary: str | None
    citations: list[dict[str, Any]]
    chart_spec: dict[str, Any] | None
    chart_ref: str | None
    report_ref: str | None
    result: dict[str, Any] | None
    trace: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    warnings: list[dict[str, Any]]
    branch_status: str | None
    model_calls: list[str]
    executed_nodes: list[str]
    completed: bool


def normalize_conversation(turns: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for turn in (turns or [])[-MAX_CONVERSATION_TURNS:]:
        if not isinstance(turn, dict):
            continue
        role = str(turn.get("role") or "user").strip().lower()
        if role not in {"user", "assistant", "system"}:
            role = "user"
        content = truncate_text(str(turn.get("content") or "").strip(), MAX_CONVERSATION_CONTENT)
        if content:
            normalized.append({"role": role, "content": content})

    while len(json.dumps(normalized, ensure_ascii=False)) > MAX_CONVERSATION_CONTEXT and normalized:
        normalized.pop(0)
    return normalized


def create_initial_state(
    question: str,
    *,
    conversation_context: list[dict[str, Any]] | None = None,
    thread_id: str | None = None,
    run_id: str | None = None,
) -> AnalyticsGraphState:
    state: AnalyticsGraphState = {
        "state_version": "1.0",
        "run_id": run_id or str(uuid4()),
        "thread_id": thread_id,
        "question": str(question),
        "normalized_question": "",
        "conversation_context": normalize_conversation(conversation_context),
        "route": None,
        "route_confidence": None,
        "route_decision": {},
        "current_stage": "created",
        "next_stage": "normalize_input",
        "doc_hits": [],
        "document_query": "",
        "retrieval_method": None,
        "retrieval_fallback_used": False,
        "retrieval_status": None,
        "business_rule_hits": [],
        "schema_hits": [],
        "sql": None,
        "sql_validation": None,
        "sql_result_preview": None,
        "sql_execution": None,
        "sql_repair_count": 0,
        "sql_repair": None,
        "sql_risk": None,
        "approval_required": False,
        "approval_status": None,
        "summary": None,
        "citations": [],
        "chart_spec": None,
        "chart_ref": None,
        "report_ref": None,
        "result": None,
        "trace": [],
        "errors": [],
        "warnings": [],
        "branch_status": None,
        "model_calls": [],
        "executed_nodes": [],
        "completed": False,
    }
    assert_json_native(state)
    return state


def assert_json_native(state: dict[str, Any]) -> None:
    json.dumps(to_json_value(state), ensure_ascii=False, allow_nan=False)
