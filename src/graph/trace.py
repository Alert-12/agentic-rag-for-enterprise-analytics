from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Callable

from src.graph.constants import MAX_TRACE_DETAIL_TEXT, MAX_TRACE_EVENTS
from src.schemas import StructuredError
from src.schemas.common import to_json_value


def trace_event(node: str, *, status: str, duration_ms: float, details: dict | None = None) -> dict:
    safe_details = to_json_value(details or {}, max_text_length=MAX_TRACE_DETAIL_TEXT)
    return {
        "node": node,
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "duration_ms": round(duration_ms, 3),
        "details": safe_details,
    }


def run_traced(
    node: str,
    state: dict[str, Any],
    action: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        update = action()
        status = update.pop("_trace_status", "ok")
        details = update.pop("_trace_details", None) or {
            "route": update.get("route"),
            "next_stage": update.get("next_stage"),
        }
    except Exception as exc:  # Each node converts failures into a bounded state error.
        error = StructuredError.from_exception(
            "GRAPH_NODE_ERROR", exc, stage=node, public_message=f"Graph node {node} failed."
        ).to_dict()
        update = {
            "errors": [*(state.get("errors") or []), error],
            "next_stage": "quality_gate",
        }
        status = "error"
        details = {"error_code": error["code"]}
    duration = (time.perf_counter() - started) * 1000
    update["current_stage"] = node
    update["trace"] = [*(state.get("trace") or []), trace_event(
        node, status=status, duration_ms=duration, details=details
    )][-MAX_TRACE_EVENTS:]
    update["executed_nodes"] = [*(state.get("executed_nodes") or []), node]
    return update
