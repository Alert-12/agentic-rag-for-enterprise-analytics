from __future__ import annotations

from typing import Any, Callable

import pandas as pd

from src.agents.analytics_agent import (
    answer_from_docs,
    generate_data_report,
    generate_sql,
    recommend_chart,
    repair_sql,
    summarize_results,
)


class GenerationError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class GenerationService:
    """Thin injectable facade over the existing, shared prompt implementations."""

    def __init__(self, *, chat_client: Callable[..., str] | None = None) -> None:
        self._chat_client = chat_client

    def generate_grounded_answer(
        self,
        *,
        question: str,
        doc_hits: list[dict[str, Any]],
        conversation_context: str | None,
        route_context: str | None,
    ) -> str:
        result = answer_from_docs(
            question,
            conversation_context=conversation_context,
            route_context=route_context,
            retrieved_hits=doc_hits,
            chat_client=self._chat_client,
        )
        if result.get("error_code"):
            raise GenerationError(result["error_code"], "Grounded answer generation failed.")
        return str(result.get("answer") or "")

    def generate_sql_draft(
        self,
        *,
        question: str,
        doc_hits: list[dict[str, Any]],
        schema_hits: list[dict[str, Any]],
        conversation_context: str | None,
        route_context: str | None,
    ) -> str:
        sql = generate_sql(
            question,
            conversation_context=conversation_context,
            route_context=route_context,
            doc_hits=doc_hits,
            schema_hits=schema_hits,
            chat_client=self._chat_client,
        )
        if not sql:
            raise GenerationError("LLM_EMPTY", "SQL generation returned an empty response.")
        return sql

    def repair_sql_draft(
        self,
        *,
        question: str,
        failed_sql: str,
        sql_error: str,
        schema_hits: list[dict[str, Any]],
        conversation_context: str | None,
    ) -> str:
        repaired = repair_sql(
            question=question,
            failed_sql=failed_sql,
            sql_error=sql_error,
            conversation_context=conversation_context,
            schema_hits=schema_hits,
            chat_client=self._chat_client,
        )
        if not repaired or repaired == failed_sql:
            raise GenerationError("SQL_REPAIR_FAILED", "SQL repair did not return a changed query.")
        return repaired

    def summarize_sql_result(
        self,
        *,
        question: str,
        sql: str,
        results_df: pd.DataFrame,
        conversation_context: str | None,
    ) -> str:
        if results_df.empty:
            return "查询执行成功，但当前条件没有返回数据。"
        summary = summarize_results(
            question=question,
            sql=sql,
            results_markdown=results_df.to_string(index=False),
            conversation_context=conversation_context,
            chat_client=self._chat_client,
        )
        if not summary:
            raise GenerationError("LLM_EMPTY", "Result summary generation returned empty output.")
        return summary

    def recommend_chart(
        self,
        *,
        question: str,
        results_df: pd.DataFrame,
        conversation_context: str | None,
    ) -> dict[str, Any]:
        return recommend_chart(
            question,
            results_df,
            conversation_context=conversation_context,
            chat_client=self._chat_client,
        )

    def generate_narrative_report(
        self,
        *,
        question: str,
        sql: str,
        results_df: pd.DataFrame,
        chart_spec: dict[str, Any],
        summary: str,
        conversation_context: str | None,
    ) -> str:
        return generate_data_report(
            question=question,
            sql=sql,
            results_markdown=results_df.to_string(index=False),
            chart_spec=chart_spec,
            summary=summary,
            results_df=results_df,
            conversation_context=conversation_context,
            chat_client=self._chat_client,
        )
