from __future__ import annotations

from typing import Any

import pandas as pd

from src.agents.analytics_agent import _base_result, _route_decision_context, format_conversation_context
from src.schemas import StructuredError


def conversation_text(state: dict[str, Any]) -> str:
    turns = state.get("conversation_context") or []
    return format_conversation_context(turns) if turns else ""


def route_context(state: dict[str, Any]) -> str:
    return _route_decision_context(state.get("route_decision") or {})


def structured_error(
    code: str,
    message: str,
    stage: str,
    *,
    retryable: bool = False,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return StructuredError(
        code=code,
        message=message,
        stage=stage,
        retryable=retryable,
        details=details or {},
    ).to_dict()


def warning(code: str, message: str, stage: str) -> dict[str, Any]:
    return {"code": code, "message": message, "stage": stage}


def tabular_dataframe(data: dict[str, Any] | None) -> pd.DataFrame:
    data = data or {}
    columns = list(data.get("columns") or [])
    rows = list(data.get("rows") or [])
    return pd.DataFrame(rows, columns=columns or None)


def compatibility_result(state: dict[str, Any], mode: str) -> dict[str, Any]:
    result = _base_result(state.get("normalized_question") or "", mode)
    decision = state.get("route_decision") or {}
    result.update({
        "route": mode,
        "route_confidence": state.get("route_confidence"),
        "route_decision_source": decision.get("decision_source"),
        "route_verification": decision.get("verification"),
        "intent_analysis": decision.get("intent_analysis") or {},
        "route_reason": decision.get("route_reason") or "",
        "next_step": decision.get("next_step") or "",
        "memory_context": conversation_text(state),
    })
    return result
