from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pandas as pd

from src.schemas.common import StructuredError, safe_local_ref
from src.schemas.reporting import ArtifactReference, ReportingResult
from src.services.sql_service import SQLService


def _public_chart_spec(chart_spec: dict | None) -> dict | None:
    if not chart_spec:
        return chart_spec
    return {
        key: value
        for key, value in chart_spec.items()
        if key not in {"path", "html", "content", "output_dir"}
    }


class ReportingService:
    def __init__(
        self,
        *,
        chart_creator: Callable[..., dict],
        report_creator: Callable[..., dict],
        preview_limit: int = 20,
    ) -> None:
        self._chart_creator = chart_creator
        self._report_creator = report_creator
        self._preview_limit = preview_limit

    def create_chart(
        self,
        *,
        results_df: pd.DataFrame,
        question: str,
        chart_spec: dict | None = None,
        output_dir: str | Path | None = None,
    ) -> ReportingResult:
        data = SQLService.convert_dataframe(results_df, preview_limit=self._preview_limit)
        try:
            kwargs: dict[str, Any] = {
                "results_df": results_df,
                "question": question,
                "chart_spec": chart_spec,
            }
            if output_dir is not None:
                kwargs["output_dir"] = output_dir
            chart = self._chart_creator(**kwargs)
            path = chart.get("path") if chart else None
            return ReportingResult(
                data=data,
                chart_spec=_public_chart_spec(chart_spec or chart),
                chart_ref=ArtifactReference(
                    kind="chart",
                    ref=safe_local_ref(path, "local-chart"),
                    media_type="text/html",
                    internal_path=path,
                ) if chart else None,
                warnings=[] if path else ["Chart was not generated; query data remains available."],
                internal_chart=chart,
            )
        except Exception as exc:
            return ReportingResult(
                data=data,
                chart_spec=chart_spec,
                warnings=["Chart generation failed; query data remains available."],
                error=StructuredError.from_exception(
                    "CHART_GENERATION_FAILED",
                    exc,
                    stage="chart_generation",
                ),
            )

    def create_report(self, **kwargs) -> ReportingResult:
        results_df = kwargs["results_df"]
        data = SQLService.convert_dataframe(results_df, preview_limit=self._preview_limit)
        summary = kwargs.get("summary")
        chart_spec = _public_chart_spec(kwargs.get("chart_spec"))
        try:
            report = self._report_creator(**kwargs)
            path = report.get("path") if report else None
            return ReportingResult(
                summary=summary,
                data=data,
                chart_spec=chart_spec,
                report_ref=ArtifactReference(
                    kind="report",
                    ref=safe_local_ref(path, "local-report"),
                    media_type="text/markdown",
                    internal_path=path,
                ) if report else None,
                report_markdown=report.get("content") if report else None,
                internal_report=report,
            )
        except Exception as exc:
            return ReportingResult(
                summary=summary,
                data=data,
                chart_spec=chart_spec,
                warnings=["Report generation failed; summary and query data remain available."],
                error=StructuredError.from_exception(
                    "REPORT_GENERATION_FAILED",
                    exc,
                    stage="report_generation",
                ),
            )
