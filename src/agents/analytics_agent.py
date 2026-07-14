from __future__ import annotations

import json
import logging
import re
from functools import lru_cache

from src.config import settings
from src.agents.charting import infer_chart_spec, normalize_chart_spec
from src.agents.reporting import build_fallback_report_text
from src.llm.qwen_client import simple_chat
from src.prompts.system_prompts import (
    ANALYTICS_AGENT_SYSTEM_PROMPT,
    CHART_SPEC_SYSTEM_PROMPT,
    DATA_REPORT_SYSTEM_PROMPT,
    DOC_QA_SYSTEM_PROMPT,
    RESULT_SUMMARY_SYSTEM_PROMPT,
    ROUTER_CLASSIFIER_SYSTEM_PROMPT,
    ROUTER_VERIFIER_SYSTEM_PROMPT,
)
from src.rag.schema_registry import render_schema_context
from src.schemas import KnowledgeSearchRequest, SQLExecutionRequest, SchemaLookupRequest
from src.services import ServiceContainer, build_services

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_services() -> ServiceContainer:
    """Return the lazy default services; tests may inject a container by patching this function."""
    return build_services(settings)

ROUTE_LABELS = {
    "general",
    "doc_qa",
    "sql_analysis",
    "clarification_needed",
    "out_of_scope",
}

ROUTE_DIRECT_CONFIDENCE = 0.80
ROUTE_VERIFIER_CONFIDENCE = 0.80

DEFINITION_MARKERS = {
    "什么是",
    "是什么",
    "是什么意思",
    "定义",
    "口径",
    "规则",
    "介绍",
    "区别",
}
ANALYTICS_ACTION_MARKERS = {
    "趋势",
    "分布",
    "占比",
    "排名",
    "top",
    "最高",
    "最低",
    "对比",
    "影响因素",
    "增长",
    "增速",
    "同比",
    "环比",
    "多少",
    "哪些",
    "哪个",
    "按月",
    "按年",
    "分组",
}
IN_SCOPE_MARKERS = {
    "olist",
    "kpi",
    "gmv",
    "aov",
    "订单",
    "商品",
    "类目",
    "客户",
    "州",
    "城市",
    "支付",
    "评分",
    "交付",
    "卖家",
}
VAGUE_ANALYTICS_MARKERS = {"最近", "增长怎么样", "表现", "好不好", "怎么样"}

ERROR_MESSAGES = {
    "OUT_OF_SCOPE": "当前问题超出系统支持范围。",
    "CLARIFICATION_NEEDED": "当前问题还不够明确，不能安全进入 SQL 分析。",
    "DOC_RETRIEVAL_EMPTY": "未检索到相关知识文档。",
    "LLM_EMPTY": "模型暂时没有返回有效内容，请稍后重试或换一种问法。",
    "LLM_REQUEST_FAILED": "模型服务暂时不可用，请稍后重试。",
    "SQL_GENERATION_FAILED": "SQL 生成失败，请换一种更明确的分析问法。",
    "SQL_LINT_FAILED": "SQL 未通过安全检查。",
    "SQL_EXECUTION_FAILED": "查询执行失败，请换一种问法。",
}


def _base_result(question: str, mode: str) -> dict:
    return {
        "ok": True,
        "mode": mode,
        "question": question,
        "route": None,
        "route_confidence": None,
        "route_decision_source": None,
        "route_verification": None,
        "intent_analysis": {},
        "next_step": "",
        "needs_clarification": False,
        "clarification_question": "",
        "doc_hits": [],
        "schema_hits": [],
        "sql": None,
        "lint_result": None,
        "results_df": None,
        "sql_error": None,
        "sql_repair": None,
        "route_reason": "",
        "memory_context": "",
        "chart_spec": None,
        "chart": None,
        "report": None,
        "summary": None,
        "error_code": None,
        "error_message": None,
    }


def _error_result(
    question: str,
    mode: str,
    error_code: str,
    *,
    summary: str | None = None,
    doc_hits: list[dict] | None = None,
    schema_hits: list[dict] | None = None,
    sql: str | None = None,
    lint_result: dict | None = None,
    sql_error: str | None = None,
    sql_repair: dict | None = None,
) -> dict:
    result = _base_result(question=question, mode=mode)
    result.update(
        {
            "ok": False,
            "doc_hits": doc_hits or [],
            "schema_hits": schema_hits or [],
            "sql": sql,
            "lint_result": lint_result,
            "sql_error": sql_error,
            "sql_repair": sql_repair,
            "summary": summary or ERROR_MESSAGES.get(error_code, "请求处理失败。"),
            "error_code": error_code,
            "error_message": ERROR_MESSAGES.get(error_code, "请求处理失败。"),
        }
    )
    return result


def _clean_sql_response(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```sql\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip().rstrip(";")


def _extract_json_object(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped

    match = re.search(r"\{[\s\S]*\}", stripped)
    if not match:
        raise ValueError("No JSON object found in classifier response.")
    return match.group(0)


def _parse_json_object_or_none(text: str) -> dict | None:
    try:
        return json.loads(_extract_json_object(text))
    except Exception:
        return None


def _dataframe_prompt_context(results_df, max_rows: int = 10) -> str:
    columns = [
        f"{column}: {str(dtype)}"
        for column, dtype in results_df.dtypes.items()
    ]
    preview = results_df.head(max_rows).to_string(index=False)
    return (
        f"Columns:\n- " + "\n- ".join(columns) + "\n\n"
        f"Result preview:\n{preview}"
    )


def _truncate_text(value, max_chars: int = 1000) -> str:
    text = "" if value is None else str(value).strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def _safe_json(value) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except TypeError:
        return str(value)


def _string_list(value, max_items: int = 5, max_chars: int = 80) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw_items = [value]
    elif isinstance(value, list):
        raw_items = value
    else:
        raw_items = [value]

    items = []
    for item in raw_items:
        text = _truncate_text(item, max_chars)
        if text:
            items.append(text)
        if len(items) >= max_items:
            break
    return items


def _default_intent_analysis(question: str, route_label: str) -> dict:
    return {
        "summary": _truncate_text(question, 160),
        "analysis_goal": "",
        "metrics": [],
        "dimensions": [],
        "time_range": "",
        "filters": [],
        "is_follow_up": False,
        "context_used": [],
        "route_label": route_label,
    }


def _normalize_intent_analysis(value, question: str, route_label: str) -> dict:
    intent = _default_intent_analysis(question, route_label)
    if not isinstance(value, dict):
        return intent

    intent.update(
        {
            "summary": _truncate_text(value.get("summary") or intent["summary"], 220),
            "analysis_goal": _truncate_text(value.get("analysis_goal"), 220),
            "metrics": _string_list(value.get("metrics")),
            "dimensions": _string_list(value.get("dimensions")),
            "time_range": _truncate_text(value.get("time_range"), 80),
            "filters": _string_list(value.get("filters")),
            "is_follow_up": bool(value.get("is_follow_up", False)),
            "context_used": _string_list(value.get("context_used"), max_items=4, max_chars=120),
            "route_label": route_label,
        }
    )
    return intent


def _format_result_memory(result: dict) -> str:
    parts = []
    mode = result.get("mode") or result.get("route")
    if mode:
        parts.append(f"Assistant route: {mode}")
    if result.get("intent_analysis"):
        parts.append(f"Intent analysis: {_truncate_text(_safe_json(result['intent_analysis']), 700)}")
    if result.get("next_step"):
        parts.append(f"Next step: {_truncate_text(result['next_step'], 240)}")
    if result.get("summary"):
        parts.append(f"Assistant summary: {_truncate_text(result['summary'], 600)}")
    if result.get("sql"):
        parts.append(f"Generated SQL: {_truncate_text(result['sql'], 900)}")
    if result.get("chart_spec"):
        parts.append(f"Chart spec: {_truncate_text(_safe_json(result['chart_spec']), 500)}")

    results_df = result.get("results_df")
    if results_df is not None:
        try:
            columns = ", ".join(str(column) for column in results_df.columns)
            preview = results_df.head(5).to_string(index=False)
            parts.append(f"Result columns: {columns}")
            parts.append(f"Result preview:\n{_truncate_text(preview, 900)}")
        except Exception:
            logger.debug("Failed to format result dataframe for memory context.", exc_info=True)

    return "\n".join(parts)


def format_conversation_context(messages: list[dict] | None, max_turns: int = 4, max_chars: int = 4000) -> str:
    if not messages:
        return ""

    snippets = []
    for message in messages:
        if not isinstance(message, dict):
            continue

        role = message.get("role")
        content = _truncate_text(message.get("content"), 700)
        result = message.get("result")

        if role == "user" and content:
            snippets.append(f"User question: {content}")
        elif role == "assistant":
            if isinstance(result, dict) and result:
                result_memory = _format_result_memory(result)
                if result_memory:
                    snippets.append(result_memory)
            elif content:
                snippets.append(f"Assistant answer: {content}")

    if not snippets:
        return ""

    recent_snippets = snippets[-max_turns * 2 :]
    context = "\n\n".join(
        f"Memory item {index + 1}:\n{snippet}"
        for index, snippet in enumerate(recent_snippets)
    )
    return _truncate_text(context, max_chars)


def _memory_prompt_block(conversation_context: str | None) -> str:
    if not conversation_context:
        return "历史会话上下文:\n无"
    return (
        "历史会话上下文（仅用于理解当前追问、省略指代、延续分析口径；不要机械复述）:\n"
        f"{conversation_context}"
    )


def _route_decision_context(route: dict | None) -> str:
    if not route:
        return ""
    payload = {
        "label": route.get("label"),
        "confidence": route.get("confidence"),
        "intent_analysis": route.get("intent_analysis") or {},
        "route_reason": route.get("route_reason") or "",
        "next_step": route.get("next_step") or "",
    }
    return _truncate_text(_safe_json(payload), 1800)


def _contextual_search_query(question: str, conversation_context: str | None) -> str:
    if not conversation_context:
        return question
    return (
        f"{question}\n\n"
        "历史上下文摘要:\n"
        f"{_truncate_text(conversation_context, 1600)}"
    )


def resolve_follow_up_question(question: str, conversation_context: str | None) -> str:
    if not _should_force_sql_follow_up(question, conversation_context):
        return question

    context = conversation_context or ""
    additions = []
    years = sorted(set(re.findall(r"20\d{2}", context)))
    if years:
        if len(years) == 1:
            additions.append(f"继承上一轮时间范围：{years[0]}年。")
        else:
            additions.append(f"继承上一轮时间范围：{', '.join(years)}。")

    lowered_context = context.lower()
    if any(marker in context for marker in ["收益", "营收", "收入", "销售额"]) or any(
        marker in lowered_context
        for marker in ["gmv", "payment_value_total", "monthly_revenue"]
    ):
        additions.append("继承上一轮指标口径：收益按 GMV/支付金额统计。")
    elif any(marker in context for marker in ["订单量", "订单数"]) or "order_count" in lowered_context:
        additions.append("继承上一轮指标口径：订单量按订单数统计。")

    if any(marker in question for marker in ["州", "各州", "那个州", "哪个州", "哪些州"]):
        additions.append("当前追问维度：按客户州 customer_state 分组，贡献多表示按继承指标降序排名。")
    if any(marker in question for marker in ["城市", "哪个城市", "那些城市"]):
        additions.append("当前追问维度：按客户城市 customer_city 分组，贡献多表示按继承指标降序排名。")
    if any(marker in question for marker in ["支付方式", "付款方式"]):
        additions.append("当前追问维度：按支付方式 payment_type_primary 或 payment_type 分组。")

    if not additions:
        return question

    return (
        f"{question}\n\n"
        "追问补全说明:\n"
        + "\n".join(f"- {item}" for item in additions)
    )


def _looks_like_follow_up(question: str) -> bool:
    stripped = question.strip().lower()
    follow_up_markers = [
        "那",
        "哪个",
        "那个",
        "哪些",
        "这个",
        "刚才",
        "上面",
        "继续",
        "还有",
        "再",
        "呢",
        "换成",
        "改成",
        "展开",
        "为什么",
        "用",
        "地图",
        "折线",
        "柱状",
        "2017",
        "2018",
    ]
    return any(marker in stripped for marker in follow_up_markers)


def _looks_like_analytics_follow_up(question: str) -> bool:
    stripped = question.strip().lower()
    if any(marker in stripped for marker in ["谢谢", "不用", "没事", "可以了"]):
        return False

    analytics_follow_up_markers = [
        "哪个",
        "那个",
        "哪些",
        "各州",
        "州",
        "城市",
        "品类",
        "支付方式",
        "贡献",
        "占比",
        "排名",
        "最多",
        "最高",
        "最低",
        "多",
        "少",
        "对比",
        "换成",
        "改成",
        "按",
        "维度",
        "地图",
        "柱状",
        "折线",
    ]
    return any(marker in stripped for marker in analytics_follow_up_markers)


def _context_points_to_route(conversation_context: str | None, route_label: str) -> bool:
    if not conversation_context:
        return False
    lowered = conversation_context.lower()
    return (
        f"assistant route: {route_label}" in lowered
        or f'"route": "{route_label}"' in lowered
        or f'"mode": "{route_label}"' in lowered
    )


def _should_force_sql_follow_up(question: str, conversation_context: str | None) -> bool:
    if not _context_points_to_route(conversation_context, "sql_analysis"):
        return False
    if not conversation_context:
        return False
    has_prior_analysis_surface = any(
        marker in conversation_context
        for marker in ["Generated SQL:", "Result columns:", "Chart spec:", "Assistant summary:"]
    )
    return has_prior_analysis_surface and (
        _looks_like_follow_up(question) or _looks_like_analytics_follow_up(question)
    )


def _apply_contextual_route_override(question: str, route: dict, conversation_context: str | None) -> dict:
    if route.get("label") not in {"clarification_needed", "out_of_scope"}:
        return _complete_route_metadata(route, question)
    if not _should_force_sql_follow_up(question, conversation_context):
        return _complete_route_metadata(route, question)

    overridden = dict(route)
    overridden.update(
        {
            "label": "sql_analysis",
            "confidence": max(float(route.get("confidence", 0.0)), 0.72),
            "needs_clarification": False,
            "clarification_question": "",
            "route_reason": route.get("route_reason")
            or "当前问题是对上一轮 SQL 分析的追问，历史上下文已经提供指标或时间口径，因此继续进入 SQL 分析。",
            "next_step": "继承上一轮分析口径，检索 schema 并生成新的只读 SQL。",
        }
    )
    return _complete_route_metadata(overridden, question)


def _route_reason(route: dict) -> str:
    label = route.get("label", "unknown")
    confidence = route.get("confidence")
    confidence_text = f"{float(confidence):.2f}" if isinstance(confidence, (int, float)) else "n/a"
    model_reason = _truncate_text(route.get("route_reason"), 260)
    next_step = _truncate_text(route.get("next_step"), 180)
    if model_reason:
        if next_step:
            return f"{model_reason} Next step: {next_step}. Route confidence: {confidence_text}."
        return f"{model_reason} Route confidence: {confidence_text}."

    reasons = {
        "general": "命中通用说明、身份或能力介绍类问题，因此直接返回系统说明。",
        "doc_qa": "命中定义、KPI、业务规则或公司背景类问题，因此走文档 RAG 问答链路。",
        "sql_analysis": "命中明确的数据分析意图，因此进入 schema 检索、Text-to-SQL、安全检查、执行、图表和报告生成链路。",
        "clarification_needed": "问题有分析意图但缺少关键指标、维度或时间范围，因此先要求用户澄清。",
        "out_of_scope": "问题超出现有 Olist 数据和知识库范围，因此拒绝继续执行。",
    }
    return f"{reasons.get(label, '当前问题未命中已知路由。')} Route confidence: {confidence_text}."


def _route_next_step(label: str) -> str:
    mapping = {
        "general": "直接返回产品能力说明或通用回答。",
        "doc_qa": "检索本地知识库并基于文档回答。",
        "sql_analysis": "检索 schema，生成只读 SQL，执行后生成总结、图表和报告。",
        "clarification_needed": "先向用户追问缺失的指标、维度或时间范围。",
        "out_of_scope": "拒绝超出当前 Olist 数据和知识库范围的请求。",
    }
    return mapping.get(label, "停止执行并返回路由错误。")


def _complete_route_metadata(route: dict, question: str) -> dict:
    completed = dict(route)
    label = completed.get("label", "unknown")
    completed["intent_analysis"] = _normalize_intent_analysis(
        completed.get("intent_analysis"),
        question=question,
        route_label=label,
    )
    completed["route_reason"] = _truncate_text(completed.get("route_reason"), 260)
    completed["next_step"] = _truncate_text(completed.get("next_step") or _route_next_step(label), 180)
    return completed


def _has_marker(text: str, markers: set[str]) -> bool:
    return any(marker in text for marker in markers)


def validate_route_decision(
    question: str,
    route: dict,
    conversation_context: str | None = None,
) -> dict:
    """Check route semantics without trusting model-reported confidence."""
    lowered = question.lower().strip()
    label = route.get("label")
    issues = []
    has_definition_intent = _has_marker(lowered, DEFINITION_MARKERS)
    has_analytics_action = _has_marker(lowered, ANALYTICS_ACTION_MARKERS)
    has_in_scope_entity = _has_marker(lowered, IN_SCOPE_MARKERS)
    has_vague_analytics = _has_marker(lowered, VAGUE_ANALYTICS_MARKERS)
    sql_follow_up = _should_force_sql_follow_up(question, conversation_context)
    intent_analysis = route.get("intent_analysis") or {}
    has_metric_slot = bool(intent_analysis.get("metrics"))
    has_scope_slot = bool(intent_analysis.get("dimensions") or intent_analysis.get("time_range"))

    if label not in ROUTE_LABELS:
        issues.append("unknown_route_label")
    elif label == "general" and (has_definition_intent or has_analytics_action or has_in_scope_entity):
        issues.append("in_scope_request_routed_to_general")
    elif label == "doc_qa" and has_analytics_action and not has_definition_intent:
        issues.append("analytical_request_routed_to_doc_qa")
    elif label == "sql_analysis" and has_definition_intent and not has_analytics_action:
        issues.append("definition_request_routed_to_sql")
    elif (
        label == "sql_analysis"
        and has_vague_analytics
        and not sql_follow_up
        and not (has_metric_slot and has_scope_slot)
    ):
        issues.append("underspecified_request_routed_to_sql")
    elif label == "out_of_scope" and (
        has_definition_intent or has_analytics_action or has_in_scope_entity or sql_follow_up
    ):
        issues.append("in_scope_request_routed_out_of_scope")

    if label == "clarification_needed" and not route.get("clarification_question"):
        issues.append("missing_clarification_question")

    return {
        "ok": not issues,
        "issues": issues,
        "signals": {
            "definition_intent": has_definition_intent,
            "analytics_action": has_analytics_action,
            "in_scope_entity": has_in_scope_entity,
            "vague_analytics": has_vague_analytics,
            "sql_follow_up": sql_follow_up,
            "metric_slot": has_metric_slot,
            "scope_slot": has_scope_slot,
        },
    }


def _attach_route_trace(route: dict, *, source: str, verification: dict) -> dict:
    traced = dict(route)
    traced["decision_source"] = source
    traced["verification"] = verification
    return traced


def _clarification_route(question: str, verification: dict) -> dict:
    route = _complete_route_metadata(
        {
            "label": "clarification_needed",
            "confidence": 0.50,
            "needs_clarification": True,
            "clarification_question": "我还不能可靠判断你的意图。你想查询数据结果，还是了解指标定义或业务规则？",
            "route_reason": "主路由与复核结果不一致或均未通过规则校验，因此停止自动路由并请求澄清。",
            "next_step": "请用户确认是数据分析还是知识问答。",
        },
        question=question,
    )
    return _attach_route_trace(route, source="clarification_fallback", verification=verification)


def _fallback_route(question: str, conversation_context: str | None = None) -> dict:
    lowered = question.lower().strip()

    general_markers = [
        "你是谁",
        "你能做什么",
        "你可以做什么",
        "你好",
        "hello",
        "hi",
        "hey",
        "在吗",
        "介绍一下你自己",
    ]
    if any(marker in lowered for marker in general_markers):
        return {
            "label": "general",
            "confidence": 0.55,
            "needs_clarification": False,
            "clarification_question": "",
        }

    if _looks_like_follow_up(question):
        if _context_points_to_route(conversation_context, "sql_analysis"):
            return {
                "label": "sql_analysis",
                "confidence": 0.72,
                "needs_clarification": False,
                "clarification_question": "",
            }
        if _context_points_to_route(conversation_context, "doc_qa"):
            return {
                "label": "doc_qa",
                "confidence": 0.56,
                "needs_clarification": False,
                "clarification_question": "",
            }

    has_definition_intent = _has_marker(lowered, DEFINITION_MARKERS)
    has_analytics_action = _has_marker(lowered, ANALYTICS_ACTION_MARKERS)
    has_in_scope_entity = _has_marker(lowered, IN_SCOPE_MARKERS)
    has_vague_analytics = _has_marker(lowered, VAGUE_ANALYTICS_MARKERS)

    if has_analytics_action:
        if has_vague_analytics and not has_in_scope_entity:
            return {
                "label": "clarification_needed",
                "confidence": 0.51,
                "needs_clarification": True,
                "clarification_question": "你想看哪个指标、按什么维度、以及时间范围是什么？",
            }
        return {
            "label": "sql_analysis",
            "confidence": 0.52,
            "needs_clarification": False,
            "clarification_question": "",
        }

    if has_definition_intent or any(marker in lowered for marker in ["公司", "kpi", "gmv", "aov"]):
        return {
            "label": "doc_qa",
            "confidence": 0.55,
            "needs_clarification": False,
            "clarification_question": "",
        }

    if has_vague_analytics or has_in_scope_entity:
        return {
            "label": "clarification_needed",
            "confidence": 0.50,
            "needs_clarification": True,
            "clarification_question": "你想看哪个指标、按什么维度、以及时间范围是什么？",
        }

    return {
        "label": "out_of_scope",
        "confidence": 0.5,
        "needs_clarification": False,
        "clarification_question": "",
    }


def _normalize_route_payload(payload: dict, question: str) -> dict:
    label = payload.get("label")
    confidence = payload.get("confidence")
    needs_clarification = payload.get("needs_clarification")
    clarification_question = payload.get("clarification_question", "")
    route_reason = payload.get("route_reason", "")
    next_step = payload.get("next_step", "")
    intent_analysis = payload.get("intent_analysis")

    if label not in ROUTE_LABELS:
        raise ValueError(f"Invalid route label: {label}")
    if not isinstance(confidence, (int, float)):
        raise ValueError("Classifier confidence must be numeric.")
    if not isinstance(needs_clarification, bool):
        raise ValueError("Classifier needs_clarification must be boolean.")
    if not isinstance(clarification_question, str):
        raise ValueError("Classifier clarification_question must be string.")

    normalized = {
        "label": label,
        "confidence": max(0.0, min(1.0, float(confidence))),
        "needs_clarification": needs_clarification,
        "clarification_question": clarification_question.strip(),
        "intent_analysis": _normalize_intent_analysis(intent_analysis, question, label),
        "route_reason": _truncate_text(route_reason, 260),
        "next_step": _truncate_text(next_step or _route_next_step(label), 180),
    }

    if normalized["label"] == "clarification_needed":
        normalized["needs_clarification"] = True
        if not normalized["clarification_question"]:
            normalized["clarification_question"] = "你想看哪个指标、按什么维度、以及时间范围是什么？"
    else:
        normalized["needs_clarification"] = False
        normalized["clarification_question"] = ""

    return normalized


def classify_question(question: str, conversation_context: str | None = None) -> dict:
    prompt = (
        "请分类当前这条用户问题，并严格返回 JSON。"
        "如果当前问题是追问、省略表达或指代问题，请结合历史会话上下文判断当前真实意图；"
        "但 label 只描述当前问题下一步应该进入的路线。\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"用户问题:\n{question}"
    )
    raw_response = simple_chat(prompt, system_message=ROUTER_CLASSIFIER_SYSTEM_PROMPT)
    payload = json.loads(_extract_json_object(raw_response))
    return _normalize_route_payload(payload, question)


def verify_route_decision(
    question: str,
    primary_route: dict,
    validation: dict,
    conversation_context: str | None = None,
) -> dict:
    prompt = (
        "请独立复核当前问题应该进入哪条路线，并严格返回 JSON。"
        "先根据用户问题和历史上下文自行判断，再审计候选路由；不要默认候选路由正确。\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"用户问题:\n{question}\n\n"
        f"候选路由:\n{_safe_json(primary_route)}\n\n"
        f"确定性校验结果:\n{_safe_json(validation)}"
    )
    raw_response = simple_chat(prompt, system_message=ROUTER_VERIFIER_SYSTEM_PROMPT)
    payload = json.loads(_extract_json_object(raw_response))
    return _normalize_route_payload(payload, question)


def safe_classify_question(question: str, conversation_context: str | None = None) -> dict:
    try:
        primary_route = classify_question(question, conversation_context=conversation_context)
    except Exception:
        logger.exception("Question classification failed for question: %s", question)
        fallback = _complete_route_metadata(
            _fallback_route(question, conversation_context=conversation_context),
            question=question,
        )
        fallback = _apply_contextual_route_override(
            question=question,
            route=fallback,
            conversation_context=conversation_context,
        )
        return _attach_route_trace(
            fallback,
            source="deterministic_fallback",
            verification={
                "attempted": False,
                "outcome": "primary_router_error",
            },
        )

    primary_route = _apply_contextual_route_override(
        question=question,
        route=primary_route,
        conversation_context=conversation_context,
    )
    primary_validation = validate_route_decision(
        question,
        primary_route,
        conversation_context=conversation_context,
    )
    verification = {
        "attempted": False,
        "primary_label": primary_route.get("label"),
        "primary_confidence": primary_route.get("confidence"),
        "primary_validation": primary_validation,
        "outcome": "primary_accepted",
    }

    if primary_validation["ok"] and primary_route["confidence"] >= ROUTE_DIRECT_CONFIDENCE:
        return _attach_route_trace(primary_route, source="primary", verification=verification)

    verification["attempted"] = True
    try:
        verifier_route = verify_route_decision(
            question=question,
            primary_route=primary_route,
            validation=primary_validation,
            conversation_context=conversation_context,
        )
        verifier_route = _apply_contextual_route_override(
            question=question,
            route=verifier_route,
            conversation_context=conversation_context,
        )
        verifier_validation = validate_route_decision(
            question,
            verifier_route,
            conversation_context=conversation_context,
        )
    except Exception:
        logger.exception("Route verification failed for question: %s", question)
        verification["outcome"] = "verifier_error"
        fallback = _complete_route_metadata(
            _fallback_route(question, conversation_context=conversation_context),
            question=question,
        )
        fallback = _apply_contextual_route_override(
            question=question,
            route=fallback,
            conversation_context=conversation_context,
        )
        return _attach_route_trace(fallback, source="deterministic_fallback", verification=verification)

    verification.update(
        {
            "verifier_label": verifier_route.get("label"),
            "verifier_confidence": verifier_route.get("confidence"),
            "verifier_validation": verifier_validation,
        }
    )
    verifier_is_reliable = (
        verifier_validation["ok"]
        and verifier_route["confidence"] >= ROUTE_VERIFIER_CONFIDENCE
    )

    if verifier_is_reliable and verifier_route["label"] == primary_route["label"]:
        verification["outcome"] = "verifier_agreement"
        return _attach_route_trace(verifier_route, source="verifier_agreement", verification=verification)

    if verifier_is_reliable and not primary_validation["ok"]:
        verification["outcome"] = "verifier_correction"
        return _attach_route_trace(verifier_route, source="verifier_correction", verification=verification)

    verification["outcome"] = "route_conflict"
    return _clarification_route(question, verification)


def search_docs(query: str, top_k: int = 3) -> list[dict]:
    result = get_services().knowledge.search(KnowledgeSearchRequest(query=query, top_k=top_k))
    if not result.ok:
        raise RuntimeError(result.error.message if result.error else "Knowledge retrieval failed.")
    if result.fallback_used:
        logger.warning("Embedding retrieval failed; lexical fallback served query: %s", query)
    return [hit.to_legacy_dict() for hit in result.hits]


def search_schema(query: str, top_k: int = 3) -> list[dict]:
    result = get_services().schema.lookup(SchemaLookupRequest(query=query, top_k=top_k))
    if not result.ok:
        raise RuntimeError(result.error.message if result.error else "Schema retrieval failed.")
    return [item.to_legacy_dict() for item in result.objects]


def _format_doc_hit(item: dict, *, max_chars: int) -> str:
    source = item.get("path") or item.get("source_ref") or item.get("source_name") or "unknown"
    source_parts = [f"Document: {source}"]
    if item.get("modality"):
        source_parts.append(f"Modality: {item['modality']}")
    page_start = item.get("page_start", item.get("page"))
    if page_start is not None:
        page_end = item.get("page_end") or page_start
        page_label = str(page_start)
        if page_end != page_start:
            page_label += f"-{page_end}"
        source_parts.append(f"Page: {page_label}")
    if item.get("block_type"):
        source_parts.append(f"Content type: {item['block_type']}")
    source_parts.append(f"Chunk: {item.get('chunk_id', 'n/a')}")
    source_parts.append(str(item.get("content") or item.get("text") or "")[:max_chars])
    return "\n".join(source_parts)


def _render_schema_items(items: list[dict]) -> str:
    if not items:
        return "No schema metadata available."
    blocks = []
    for item in items:
        columns = item.get("columns") or []
        column_names = [
            str(column.get("name") or "") if isinstance(column, dict) else str(column)
            for column in columns[:20]
        ]
        metadata = item.get("metadata") or {}
        questions = item.get("business_questions") or item.get("business_rules") or []
        blocks.append("\n".join([
            f"Table: {item.get('name') or ''}",
            f"Layer: {item.get('layer') or metadata.get('layer') or 'view'}",
            f"Description: {item.get('description') or ''}",
            f"Columns: {', '.join(column_names)}",
            f"Questions: {', '.join(str(value) for value in questions)}",
        ]))
    return "\n\n".join(blocks)


def _chat_call(chat_client, prompt: str, *, system_message: str) -> str:
    client = chat_client or simple_chat
    return client(prompt, system_message=system_message)


def answer_general_question(question: str) -> dict:
    answer = (
        "我是一个 Enterprise Analytics Copilot 原型。"
        "我主要支持通用说明、KPI/业务规则问答，以及基于 DuckDB 的只读经营分析。"
        "当前用 Olist 公开数据和本地知识库来模拟企业内部 AI 应用场景。"
        "如果分析问题不够明确，我会先要求澄清；如果超出当前数据和文档范围，我会明确拒答。"
    )
    return {
        "question": question,
        "answer": answer,
    }


def answer_from_docs(
    question: str,
    top_k: int = 3,
    conversation_context: str | None = None,
    route_context: str | None = None,
    retrieved_hits: list[dict] | None = None,
    chat_client=None,
) -> dict:
    retrieval_query = _contextual_search_query(question, conversation_context)
    doc_hits = search_docs(retrieval_query, top_k=top_k) if retrieved_hits is None else retrieved_hits
    if not doc_hits:
        return {
            "question": question,
            "doc_hits": [],
            "answer": None,
            "error_code": "DOC_RETRIEVAL_EMPTY",
        }
    doc_context = "\n\n".join(_format_doc_hit(item, max_chars=1200) for item in doc_hits)
    prompt = (
        "请严格基于下面检索到的文档片段回答用户问题。"
        "如果用户问题是追问，可以结合历史会话上下文补全指代，但回答依据仍必须来自检索文档。"
        "先直接回答，再用很短的话点出依据的文档标题或章节。"
        "如果文档不足，就明确说明缺少什么信息，不要补充常识。\n\n"
        f"路由与用户意图分析:\n{route_context or '无'}\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"问题:\n{question}\n\n"
        f"文档内容:\n{doc_context or 'No matched docs.'}"
    )
    answer = _chat_call(chat_client, prompt, system_message=DOC_QA_SYSTEM_PROMPT).strip()
    if not answer:
        return {
            "question": question,
            "doc_hits": doc_hits,
            "answer": None,
            "error_code": "LLM_EMPTY",
        }
    return {
        "question": question,
        "doc_hits": doc_hits,
        "answer": answer,
        "error_code": None,
    }


def generate_sql(
    question: str,
    conversation_context: str | None = None,
    route_context: str | None = None,
    doc_hits: list[dict] | None = None,
    schema_hits: list[dict] | None = None,
    chat_client=None,
) -> str:
    resolved_question = resolve_follow_up_question(question, conversation_context)
    retrieval_query = _contextual_search_query(resolved_question, conversation_context)
    resolved_doc_hits = search_docs(retrieval_query, top_k=2) if doc_hits is None else doc_hits
    schema_context = (
        render_schema_context(
            retrieval_query,
            top_k=3,
            allowed_layers={"view"},
            prefer_view_layer=True,
        )
        if schema_hits is None
        else _render_schema_items(schema_hits)
    )
    doc_context = "\n\n".join(
        _format_doc_hit(item, max_chars=800) for item in resolved_doc_hits
    )
    sql_constraints = []
    sql_constraints.append(
        "优先只使用 view 层对象：fact_orders、fact_order_items、fact_payments、fact_reviews、dim_customers、dim_products、dim_sellers。"
    )
    sql_constraints.append(
        "除非 schema context 明确出现，否则不要使用 raw 表或自行猜测翻译表、映射表名称。"
    )
    sql_constraints.append(
        "中文问题里的“收益、营收、收入、销售额”在本 demo 中统一按 GMV 口径理解：优先使用 fact_orders.gmv 或 fact_orders.payment_value_total 汇总；不要生成 revenue、profit、sales_amount、total_revenue 等不存在字段。"
    )
    sql_constraints.append(
        "如果问题要求月度趋势，优先使用 fact_orders.purchase_month 分组，并按月份升序排序。"
    )
    sql_constraints.append(
        "如果当前问题是“哪个/那个州贡献多、各州贡献、按州看”这类追问，要继承历史上下文里的时间范围和指标口径，并按 fact_orders.customer_state 分组；贡献多默认按继承指标的降序排名。"
    )
    if re.search(r"20\d{2}.*20\d{2}", question) and any(token in question for token in ["增长", "增速", "同比", "变化"]):
        sql_constraints.append(
            "如果是跨年份增长比较，结果中除了实体列，还要返回两个年份各自的指标值，以及增长量或增长率字段，不要只返回名称。"
        )
    if "商品" in question and "类目" not in question:
        sql_constraints.append(
            "如果结果实际只能稳定定位到 product_category_name，请按商品类目粒度返回，并在字段命名或结果逻辑上体现是类目而不是单个商品。"
        )
    prompt = (
        "请根据下面的业务问题、文档上下文和 schema 信息生成 DuckDB 可执行的只读 SQL。"
        "如果当前问题是追问，要结合历史会话上下文解析省略的指标、维度、时间范围或图表意图，"
        "但仍只生成当前问题需要的 SQL。"
        "只返回 SQL，不要添加解释，不要使用 markdown 代码块。\n\n"
        f"路由与用户意图分析:\n{route_context or '无'}\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"用户原始问题:\n{question}\n\n"
        f"当前问题（如为追问，已补全继承口径）:\n{resolved_question}\n\n"
        f"文档上下文:\n{doc_context or 'No matched docs.'}\n\n"
        f"Schema 上下文:\n{schema_context}\n\n"
        f"额外 SQL 约束:\n" + ("\n".join(f"- {item}" for item in sql_constraints) if sql_constraints else "- 无")
    )
    response = (_chat_call(
        chat_client, prompt, system_message=ANALYTICS_AGENT_SYSTEM_PROMPT
    ) or "").strip()
    return _clean_sql_response(response)


def lint_sql(sql: str) -> dict:
    return get_services().sql.validate_sql(sql).to_legacy_dict()


def run_sql(sql: str):
    result = get_services().sql.execute_readonly_sql(SQLExecutionRequest(sql=sql))
    if not result.ok:
        raise RuntimeError(result.error.message if result.error else "SQL execution failed.")
    return result.internal_dataframe


def create_result_chart(results_df, question: str, chart_spec: dict | None = None, **kwargs) -> dict:
    result = get_services().reporting.create_chart(
        results_df=results_df,
        question=question,
        chart_spec=chart_spec,
        **kwargs,
    )
    if result.error:
        raise RuntimeError(result.error.message)
    return result.internal_chart


def create_analysis_report(**kwargs) -> dict:
    result = get_services().reporting.create_report(**kwargs)
    if result.error:
        raise RuntimeError(result.error.message)
    return result.internal_report


def repair_sql(
    question: str,
    failed_sql: str,
    sql_error: str,
    conversation_context: str | None = None,
    schema_hits: list[dict] | None = None,
    chat_client=None,
) -> str:
    retrieval_query = _contextual_search_query(
        f"{question}\n\nSQL error:\n{sql_error}",
        conversation_context,
    )
    schema_context = (
        render_schema_context(
            retrieval_query,
            top_k=4,
            allowed_layers={"view"},
            prefer_view_layer=True,
        )
        if schema_hits is None
        else _render_schema_items(schema_hits)
    )
    prompt = (
        "下面这段 DuckDB SQL 执行失败了。请只基于 schema 上下文修复 SQL，"
        "保持原业务问题不变，只返回修复后的 SELECT SQL，不要解释，不要使用 markdown 代码块。\n\n"
        "修复规则:\n"
        "- 只能使用 schema 上下文里出现的 view 层表和字段。\n"
        "- “收益、营收、收入、销售额”统一按 GMV 口径理解，优先用 fact_orders.gmv 或 payment_value_total 汇总。\n"
        "- 如果是月度趋势，优先使用 purchase_month 分组并按月份升序排序。\n"
        "- 不要生成 revenue、profit、sales_amount、total_revenue 等不存在字段。\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"业务问题:\n{question}\n\n"
        f"失败 SQL:\n{failed_sql}\n\n"
        f"DuckDB 错误:\n{sql_error}\n\n"
        f"Schema 上下文:\n{schema_context}"
    )
    response = (_chat_call(
        chat_client, prompt, system_message=ANALYTICS_AGENT_SYSTEM_PROMPT
    ) or "").strip()
    return _clean_sql_response(response)


def summarize_results(
    question: str,
    sql: str,
    results_markdown: str,
    conversation_context: str | None = None,
    chat_client=None,
) -> str:
    result_lines = [line for line in results_markdown.splitlines() if line.strip()]
    header_line = result_lines[0] if result_lines else ""
    data_lines = result_lines[1:6] if len(result_lines) > 1 else []
    columns = header_line.split() if header_line else []

    entity_guidance = ""
    if "商品" in question and "类目" not in question and "product_category_name" in columns:
        entity_guidance = (
            "结果里的实体列是 product_category_name，这代表商品类目而不是单个商品。"
            "回答时必须明确写成“商品类目”，不能写成“商品”。"
        )

    evidence_guidance = ""
    if columns:
        evidence_guidance = (
            f"结果表可见列: {', '.join(columns)}。"
            "只能根据这些列解释分析口径和结论。"
        )
    if "growth_rate" not in columns and "growth_value" not in columns:
        evidence_guidance += " 如果结果里没有增长字段，不要自己补充增长率或增长量。"
    if not any(column in columns for column in ["metric_2017", "metric_2018", "value_2017", "value_2018", "gmv_2017", "gmv_2018", "sales_2017", "sales_2018", "orders_2017", "orders_2018", "cnt_2017", "cnt_2018"]):
        evidence_guidance += " 如果结果里没有分年度数值，不要自己声称 2017 或 2018 的具体值。"

    prompt = (
        "请根据业务问题、执行 SQL 和结果表，输出简洁的 business summary。"
        "如果这是追问，要说明它相对于上一轮分析延续或变化的口径。"
        "需要包含：分析口径、核心结论、业务含义、注意事项。"
        "不要输出 markdown 列表，直接输出四行中文短句。\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"业务问题:\n{question}\n\n"
        f"SQL:\n{sql}\n\n"
        f"补充约束:\n{entity_guidance or '无额外实体约束。'}\n{evidence_guidance or '无额外证据约束。'}\n\n"
        f"结果表头:\n{header_line or 'No columns'}\n\n"
        f"结果示例行:\n" + ("\n".join(data_lines) if data_lines else "No rows") + "\n\n"
        f"结果:\n{results_markdown}"
    )
    return (_chat_call(
        chat_client, prompt, system_message=RESULT_SUMMARY_SYSTEM_PROMPT
    ) or "").strip()


def recommend_chart(
    question: str,
    results_df,
    conversation_context: str | None = None,
    chat_client=None,
) -> dict:
    fallback = infer_chart_spec(results_df, question)
    if not fallback.get("y"):
        return fallback

    prompt = (
        "请根据业务问题和 SQL 结果字段，选择最适合的图表配置。\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"业务问题:\n{question}\n\n"
        f"{_dataframe_prompt_context(results_df)}"
    )
    try:
        response = _chat_call(chat_client, prompt, system_message=CHART_SPEC_SYSTEM_PROMPT) or ""
        return normalize_chart_spec(results_df, question, _parse_json_object_or_none(response))
    except Exception:
        logger.exception("Chart recommendation failed for question: %s", question)
        return fallback


def generate_data_report(
    question: str,
    sql: str,
    results_markdown: str,
    chart_spec: dict,
    summary: str,
    results_df,
    conversation_context: str | None = None,
    chat_client=None,
) -> str:
    fallback = build_fallback_report_text(
        question=question,
        summary=summary,
        chart_spec=chart_spec,
        results_df=results_df,
    )
    prompt = (
        "请基于下面的业务问题、SQL、结果预览、图表选择和摘要生成数据分析报告。\n\n"
        f"{_memory_prompt_block(conversation_context)}\n\n"
        f"业务问题:\n{question}\n\n"
        f"SQL:\n{sql}\n\n"
        f"结果预览:\n{results_markdown}\n\n"
        f"图表选择:\n{json.dumps(chart_spec, ensure_ascii=False)}\n\n"
        f"摘要:\n{summary}"
    )
    try:
        response = (_chat_call(
            chat_client, prompt, system_message=DATA_REPORT_SYSTEM_PROMPT
        ) or "").strip()
        return response or fallback
    except Exception:
        logger.exception("Data report generation failed for question: %s", question)
        return fallback


def run_analysis(
    question: str,
    preview_rows: int = 20,
    conversation_context: str | None = None,
) -> dict:
    route = safe_classify_question(question, conversation_context=conversation_context)
    mode = route["label"]
    route_reason = _route_reason(route)
    memory_context = conversation_context or ""
    route_context = _route_decision_context(route)

    def finalize(result: dict) -> dict:
        result["route"] = mode
        result["route_confidence"] = route["confidence"]
        result["route_decision_source"] = route.get("decision_source")
        result["route_verification"] = route.get("verification")
        result["intent_analysis"] = route.get("intent_analysis") or {}
        result["route_reason"] = route_reason
        result["next_step"] = route.get("next_step") or _route_next_step(mode)
        result["memory_context"] = memory_context
        return result

    if mode == "general":
        general_result = answer_general_question(question)
        result = _base_result(question=question, mode=mode)
        result["summary"] = general_result["answer"]
        return finalize(result)

    if mode == "doc_qa":
        try:
            doc_result = answer_from_docs(
                question,
                conversation_context=memory_context,
                route_context=route_context,
            )
        except Exception:
            logger.exception("Doc QA failed for question: %s", question)
            result = _error_result(question=question, mode=mode, error_code="LLM_REQUEST_FAILED")
            return finalize(result)

        if doc_result.get("error_code"):
            result = _error_result(
                question=question,
                mode=mode,
                error_code=doc_result["error_code"],
                doc_hits=doc_result.get("doc_hits", []),
            )
            return finalize(result)

        result = _base_result(question=question, mode=mode)
        result["doc_hits"] = doc_result["doc_hits"]
        result["summary"] = doc_result["answer"]
        return finalize(result)

    if mode == "clarification_needed":
        result = _error_result(
            question=question,
            mode=mode,
            error_code="CLARIFICATION_NEEDED",
            summary=route["clarification_question"] or ERROR_MESSAGES["CLARIFICATION_NEEDED"],
        )
        result["needs_clarification"] = True
        result["clarification_question"] = route["clarification_question"]
        return finalize(result)

    if mode == "out_of_scope":
        result = _error_result(
            question=question,
            mode=mode,
            error_code="OUT_OF_SCOPE",
            summary="当前问题超出 Olist 项目和现有数据文档范围。你可以问我 KPI 定义、业务规则，或者 Olist 电商经营分析问题。",
        )
        return finalize(result)

    if mode != "sql_analysis":
        result = _error_result(
            question=question,
            mode="out_of_scope",
            error_code="OUT_OF_SCOPE",
            summary="当前问题未被正确路由，系统已拒绝继续处理。",
        )
        return finalize(result)

    try:
        retrieval_query = _contextual_search_query(question, memory_context)
        doc_hits = search_docs(retrieval_query, top_k=3)
        schema_hits = search_schema(retrieval_query, top_k=3)
    except Exception:
        logger.exception("Context retrieval failed for question: %s", question)
        result = _error_result(question=question, mode=mode, error_code="OUT_OF_SCOPE")
        return finalize(result)

    try:
        sql = generate_sql(
            question,
            conversation_context=memory_context,
            route_context=route_context,
        )
    except Exception:
        logger.exception("SQL generation failed for question: %s", question)
        result = _error_result(
            question=question,
            mode=mode,
            error_code="LLM_REQUEST_FAILED",
            doc_hits=doc_hits,
            schema_hits=schema_hits,
        )
        return finalize(result)

    if not sql:
        result = _error_result(
            question=question,
            mode=mode,
            error_code="LLM_EMPTY",
            doc_hits=doc_hits,
            schema_hits=schema_hits,
        )
        return finalize(result)

    lint_result = lint_sql(sql)
    if not lint_result["ok"]:
        result = _error_result(
            question=question,
            mode=mode,
            error_code="SQL_LINT_FAILED",
            doc_hits=doc_hits,
            schema_hits=schema_hits,
            sql=sql,
            lint_result=lint_result,
            summary=f"{ERROR_MESSAGES['SQL_LINT_FAILED']} {lint_result.get('reason', '')}".strip(),
        )
        return finalize(result)

    sql_repair = None
    try:
        results_df = run_sql(sql)
    except Exception as exc:
        sql_error = _truncate_text(exc, 1000)
        logger.exception("DuckDB execution failed for question: %s", question)
        sql_repair = {
            "attempted": True,
            "repaired": False,
            "original_sql": sql,
            "error": sql_error,
        }
        try:
            repaired_sql = repair_sql(
                question=question,
                failed_sql=sql,
                sql_error=sql_error,
                conversation_context=memory_context,
            )
            sql_repair["repaired_sql"] = repaired_sql
            if not repaired_sql or repaired_sql == sql:
                raise ValueError("SQL repair did not return a changed query.")

            repaired_lint_result = lint_sql(repaired_sql)
            sql_repair["lint_result"] = repaired_lint_result
            if not repaired_lint_result["ok"]:
                raise ValueError(repaired_lint_result.get("reason", "Repaired SQL failed lint."))

            results_df = run_sql(repaired_sql)
            sql = repaired_sql
            lint_result = repaired_lint_result
            sql_repair["repaired"] = True
        except Exception as repair_exc:
            sql_repair["repair_error"] = _truncate_text(repair_exc, 1000)
            logger.exception("SQL repair failed for question: %s", question)
            result = _error_result(
                question=question,
                mode=mode,
                error_code="SQL_EXECUTION_FAILED",
                doc_hits=doc_hits,
                schema_hits=schema_hits,
                sql=sql,
                lint_result=lint_result,
                sql_error=sql_error,
                sql_repair=sql_repair,
                summary=(
                    "查询执行失败：生成 SQL 未能匹配当前数据字段。"
                    "建议将“收益”明确为 GMV 或支付金额，或查看 LLM Context 中的 SQL 错误。"
                ),
            )
            return finalize(result)

    preview_df = results_df.head(preview_rows)
    results_markdown = preview_df.to_string(index=False)
    try:
        summary = summarize_results(
            question=question,
            sql=sql,
            results_markdown=results_markdown,
            conversation_context=memory_context,
        )
    except Exception:
        logger.exception("Result summarization failed for question: %s", question)
        result = _error_result(
            question=question,
            mode=mode,
            error_code="LLM_REQUEST_FAILED",
            doc_hits=doc_hits,
            schema_hits=schema_hits,
            sql=sql,
            lint_result=lint_result,
        )
        return finalize(result)

    if not summary:
        result = _error_result(
            question=question,
            mode=mode,
            error_code="LLM_EMPTY",
            doc_hits=doc_hits,
            schema_hits=schema_hits,
            sql=sql,
            lint_result=lint_result,
        )
        return finalize(result)

    chart_spec = None
    chart = None
    try:
        chart_spec = recommend_chart(
            question=question,
            results_df=results_df,
            conversation_context=memory_context,
        )
        chart = create_result_chart(results_df=results_df, question=question, chart_spec=chart_spec)
    except Exception:
        logger.exception("Chart generation failed for question: %s", question)

    report = None
    try:
        report_text = generate_data_report(
            question=question,
            sql=sql,
            results_markdown=results_markdown,
            chart_spec=chart_spec or {},
            summary=summary,
            results_df=results_df,
            conversation_context=memory_context,
        )
        report = create_analysis_report(
            question=question,
            route_reason=route_reason,
            sql=sql,
            results_df=results_df,
            report_text=report_text,
            chart=chart,
            chart_spec=chart_spec,
            summary=summary,
        )
    except Exception:
        logger.exception("Report file generation failed for question: %s", question)

    result = _base_result(question=question, mode=mode)
    result.update(
        {
            "route": mode,
            "route_confidence": route["confidence"],
            "route_decision_source": route.get("decision_source"),
            "route_verification": route.get("verification"),
            "intent_analysis": route.get("intent_analysis") or {},
            "route_reason": route_reason,
            "next_step": route.get("next_step") or _route_next_step(mode),
            "memory_context": memory_context,
            "doc_hits": doc_hits,
            "schema_hits": schema_hits,
            "sql": sql,
            "lint_result": lint_result,
            "results_df": results_df,
            "sql_repair": sql_repair,
            "chart_spec": chart_spec,
            "chart": chart,
            "report": report,
            "summary": summary,
        }
    )
    return finalize(result)
