from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT


def _escape_markdown_cell(value: Any) -> str:
    text = "" if pd.isna(value) else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def dataframe_to_markdown(df: pd.DataFrame, max_rows: int = 20) -> str:
    if df.empty:
        return "_No rows returned._"

    preview_df = df.head(max_rows)
    headers = [_escape_markdown_cell(column) for column in preview_df.columns]
    separator = ["---" for _ in headers]
    rows = [
        [_escape_markdown_cell(value) for value in row]
        for row in preview_df.itertuples(index=False, name=None)
    ]
    table = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    table.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(table)


def build_fallback_report_text(
    question: str,
    summary: str | None,
    chart_spec: dict | None,
    results_df: pd.DataFrame,
    max_rows: int = 8,
) -> str:
    chart_type = (chart_spec or {}).get("type") or "n/a"
    chart_x = (chart_spec or {}).get("x") or "n/a"
    chart_y = (chart_spec or {}).get("y") or "n/a"
    result_preview = dataframe_to_markdown(results_df, max_rows=max_rows)
    return f"""## 业务问题
{question}

## 图表解读
系统选择 `{chart_type}` 图表，使用 `{chart_x}` 作为横轴或分类维度，使用 `{chart_y}` 作为核心指标。

## 核心发现
{summary or "当前结果已生成，但模型没有返回额外文字总结。"}

## 业务建议
优先关注结果表中排名靠前或变化明显的维度，并结合业务规则进一步拆解原因。

## 数据口径与限制
本报告仅基于当前 SQL 查询返回的结果预览生成，未展示的明细数据不参与解释。

### 结果预览
{result_preview}
"""


def create_analysis_report(
    question: str,
    route_reason: str,
    sql: str,
    results_df: pd.DataFrame,
    report_text: str,
    chart: dict | None,
    chart_spec: dict | None,
    summary: str | None = None,
    output_dir: str | Path | None = None,
    max_rows: int = 20,
) -> dict:
    report_dir = Path(output_dir or PROJECT_ROOT / "outputs" / "reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    report_path = report_dir / f"analysis_report_{timestamp}.md"

    chart_path = chart.get("path") if chart else None
    chart_type = (chart_spec or chart or {}).get("type")
    chart_x = (chart_spec or chart or {}).get("x")
    chart_y = (chart_spec or chart or {}).get("y")
    chart_reason = (chart_spec or chart or {}).get("reason")
    result_preview = dataframe_to_markdown(results_df, max_rows=max_rows)
    summary_block = summary or "_No summary generated._"

    content = f"""# Business Analysis Report

## Question

{question}

## Route

{route_reason}

## Chart

- Type: {chart_type or "n/a"}
- X: {chart_x or "n/a"}
- Y: {chart_y or "n/a"}
- Reason: {chart_reason or "n/a"}
- File: {chart_path or "n/a"}

## Executive Summary

{summary_block}

## Data Report

{report_text}

## SQL

```sql
{sql}
```

## Result Preview

{result_preview}
"""
    report_path.write_text(content, encoding="utf-8")
    return {
        "path": str(report_path),
        "format": "markdown",
        "content": report_text,
        "reason": "Generated a Markdown data report for the business question.",
    }
