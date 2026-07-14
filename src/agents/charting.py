from __future__ import annotations

from datetime import datetime
from html import escape
import math
from pathlib import Path
import re
from typing import Any

import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

from src.config import PROJECT_ROOT

SUPPORTED_CHART_TYPES = {"bar", "line", "state_map"}
BRAZIL_STATE_CODES = {
    "AC",
    "AL",
    "AP",
    "AM",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MT",
    "MS",
    "MG",
    "PA",
    "PB",
    "PR",
    "PE",
    "PI",
    "RJ",
    "RN",
    "RS",
    "RO",
    "RR",
    "SC",
    "SP",
    "SE",
    "TO",
}

STATE_TILE_POSITIONS = {
    "RR": (2, 0),
    "AP": (5, 0),
    "AM": (1, 1),
    "PA": (4, 1),
    "MA": (6, 1),
    "CE": (8, 1),
    "RN": (9, 1),
    "AC": (0, 2),
    "RO": (1, 2),
    "MT": (3, 2),
    "TO": (5, 2),
    "PI": (7, 2),
    "PB": (9, 2),
    "PE": (9, 3),
    "AL": (9, 4),
    "MS": (3, 4),
    "GO": (5, 4),
    "DF": (6, 4),
    "BA": (7, 4),
    "SE": (9, 5),
    "MG": (6, 5),
    "ES": (8, 5),
    "SP": (5, 6),
    "RJ": (7, 6),
    "PR": (5, 7),
    "SC": (5, 8),
    "RS": (4, 9),
}


def _format_value(value: float) -> str:
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    if float(value).is_integer():
        return f"{value:.0f}"
    return f"{value:.2f}"


def _looks_temporal(series: pd.Series) -> bool:
    if is_datetime64_any_dtype(series):
        return True
    sample = series.dropna().astype(str).head(10)
    if sample.empty:
        return False
    date_like_pattern = re.compile(r"\b\d{4}[-/]\d{1,2}|\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b")
    if not any(date_like_pattern.search(value) for value in sample):
        return False
    parsed = pd.to_datetime(sample, errors="coerce")
    return parsed.notna().mean() >= 0.7


def _looks_like_brazil_state_column(series: pd.Series, column_name: str = "") -> bool:
    normalized_name = column_name.lower()
    sample = series.dropna().astype(str).str.upper().str.strip().head(30)
    if sample.empty:
        return False
    state_like_count = sample.isin(BRAZIL_STATE_CODES).sum()
    if any(token in normalized_name for token in ["state", "uf", "estado"]):
        return state_like_count / len(sample) >= 0.5
    return state_like_count / len(sample) >= 0.7


def _select_chart_columns(df: pd.DataFrame) -> tuple[str | None, str | None, str]:
    numeric_columns = [column for column in df.columns if is_numeric_dtype(df[column])]
    if not numeric_columns:
        return None, None, "No numeric column is available for chart generation."

    label_columns = [column for column in df.columns if column not in numeric_columns]
    label_column = label_columns[0] if label_columns else None
    metric_column = numeric_columns[0]
    if label_column and _looks_like_brazil_state_column(df[label_column], label_column):
        chart_type = "state_map"
    elif label_column and _looks_temporal(df[label_column]):
        chart_type = "line"
    else:
        chart_type = "bar"
    return label_column, metric_column, chart_type


def infer_chart_spec(results_df: pd.DataFrame, question: str) -> dict:
    label_column, metric_column, chart_type = _select_chart_columns(results_df)
    if not metric_column:
        return {
            "type": None,
            "x": None,
            "y": None,
            "title": "Analysis Result",
            "reason": chart_type,
        }

    return {
        "type": chart_type,
        "x": label_column or "row",
        "y": metric_column,
        "title": question[:60] or "Analysis Result",
        "reason": f"Fallback chart selection using {label_column or 'row'} and {metric_column}.",
    }


def normalize_chart_spec(results_df: pd.DataFrame, question: str, chart_spec: dict | None = None) -> dict:
    fallback = infer_chart_spec(results_df, question)
    if not chart_spec or not isinstance(chart_spec, dict):
        return fallback

    columns = list(results_df.columns)
    numeric_columns = [column for column in columns if is_numeric_dtype(results_df[column])]
    if not numeric_columns:
        return fallback

    requested_type = str(chart_spec.get("type") or chart_spec.get("chart_type") or "").lower()
    chart_type = requested_type if requested_type in SUPPORTED_CHART_TYPES else fallback["type"]

    requested_x = chart_spec.get("x")
    requested_y = chart_spec.get("y")
    x_column = requested_x if requested_x in columns else fallback["x"]
    y_column = requested_y if requested_y in numeric_columns else fallback["y"]
    if not y_column:
        return fallback

    title = str(chart_spec.get("title") or fallback["title"]).strip()
    reason = str(chart_spec.get("reason") or fallback["reason"]).strip()
    return {
        "type": chart_type,
        "x": x_column,
        "y": y_column,
        "title": title[:120],
        "reason": reason[:300],
    }


def _build_svg_chart(
    rows: list[tuple[str, float]],
    metric_column: str,
    chart_type: str,
) -> str:
    width = 920
    row_height = 34
    top_padding = 56
    left_padding = 220
    plot_width = 560
    height = max(180, top_padding + len(rows) * row_height + 48)

    values = [value for _, value in rows]
    min_value = min(0.0, min(values))
    max_value = max(0.0, max(values))
    span = max_value - min_value or 1.0
    zero_x = left_padding + ((0.0 - min_value) / span) * plot_width

    elements = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(metric_column)} chart">',
        "<rect width='100%' height='100%' fill='#ffffff'/>",
        f"<text x='{left_padding}' y='28' class='chart-title'>{escape(metric_column)}</text>",
        f"<line x1='{left_padding}' y1='{top_padding - 18}' x2='{left_padding + plot_width}' y2='{top_padding - 18}' class='axis'/>",
        f"<line x1='{zero_x:.2f}' y1='{top_padding - 28}' x2='{zero_x:.2f}' y2='{height - 28}' class='zero-axis'/>",
    ]

    if chart_type == "line" and len(rows) > 1:
        points = []
        for index, (_, value) in enumerate(rows):
            x = left_padding + (index / max(1, len(rows) - 1)) * plot_width
            y = top_padding + (1 - ((value - min_value) / span)) * (height - top_padding - 70)
            points.append(f"{x:.2f},{y:.2f}")
        elements.append(f"<polyline points='{' '.join(points)}' class='line-series'/>")
        for index, (label, value) in enumerate(rows):
            x = left_padding + (index / max(1, len(rows) - 1)) * plot_width
            y = top_padding + (1 - ((value - min_value) / span)) * (height - top_padding - 70)
            elements.extend(
                [
                    f"<circle cx='{x:.2f}' cy='{y:.2f}' r='4' class='line-dot'/>",
                    f"<text x='{x:.2f}' y='{height - 28}' class='small-label' text-anchor='middle'>{escape(label[:8])}</text>",
                    f"<text x='{x + 6:.2f}' y='{y - 8:.2f}' class='value-label'>{escape(_format_value(value))}</text>",
                ]
            )
    else:
        for index, (label, value) in enumerate(rows):
            y = top_padding + index * row_height
            value_x = left_padding + ((value - min_value) / span) * plot_width
            bar_x = min(zero_x, value_x)
            bar_width = max(2.0, abs(value_x - zero_x))
            elements.extend(
                [
                    f"<text x='{left_padding - 14}' y='{y + 18}' class='label' text-anchor='end'>{escape(label[:28])}</text>",
                    f"<rect x='{bar_x:.2f}' y='{y}' width='{bar_width:.2f}' height='22' rx='3' class='bar'/>",
                    f"<text x='{left_padding + plot_width + 14}' y='{y + 17}' class='value-label'>{escape(_format_value(value))}</text>",
                ]
            )

    elements.append("</svg>")
    return "\n".join(elements)


def _color_for_value(value: float, min_value: float, max_value: float) -> str:
    if max_value == min_value:
        ratio = 1.0
    else:
        ratio = max(0.0, min(1.0, (value - min_value) / (max_value - min_value)))
    start = (219, 234, 254)
    end = (37, 99, 235)
    red = round(start[0] + (end[0] - start[0]) * ratio)
    green = round(start[1] + (end[1] - start[1]) * ratio)
    blue = round(start[2] + (end[2] - start[2]) * ratio)
    return f"rgb({red},{green},{blue})"


def _build_state_map_svg(rows: list[tuple[str, float]], metric_column: str) -> str:
    tile_size = 52
    gap = 8
    left_padding = 36
    top_padding = 60
    width = 660
    height = 650
    value_by_state = {label.upper().strip(): value for label, value in rows}
    values = list(value_by_state.values())
    min_value = min(values) if values else 0.0
    max_value = max(values) if values else 1.0

    elements = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Brazil state map for {escape(metric_column)}">',
        "<rect width='100%' height='100%' fill='#ffffff'/>",
        f"<text x='{left_padding}' y='28' class='chart-title'>Brazil State Map - {escape(metric_column)}</text>",
        f"<text x='{left_padding}' y='48' class='map-note'>Darker tiles indicate higher values. Blank states are not returned by the query.</text>",
    ]

    for state, (col, row) in STATE_TILE_POSITIONS.items():
        x = left_padding + col * (tile_size + gap)
        y = top_padding + row * (tile_size + gap)
        value = value_by_state.get(state)
        fill = _color_for_value(value, min_value, max_value) if value is not None else "#eef2f7"
        stroke = "#1f2937" if value is not None else "#cbd5e1"
        label_fill = "#ffffff" if value is not None and value >= (min_value + max_value) / 2 else "#172026"
        elements.extend(
            [
                f"<rect x='{x}' y='{y}' width='{tile_size}' height='{tile_size}' rx='8' fill='{fill}' stroke='{stroke}' stroke-width='1.2'/>",
                f"<text x='{x + tile_size / 2}' y='{y + 22}' class='state-label' text-anchor='middle' fill='{label_fill}'>{state}</text>",
            ]
        )
        if value is not None:
            elements.append(
                f"<text x='{x + tile_size / 2}' y='{y + 40}' class='state-value' text-anchor='middle' fill='{label_fill}'>{escape(_format_value(value))}</text>"
            )

    legend_x = left_padding + 430
    legend_y = height - 92
    elements.extend(
        [
            f"<text x='{legend_x}' y='{legend_y - 12}' class='map-note'>Scale</text>",
            f"<rect x='{legend_x}' y='{legend_y}' width='44' height='14' fill='{_color_for_value(min_value, min_value, max_value)}'/>",
            f"<rect x='{legend_x + 44}' y='{legend_y}' width='44' height='14' fill='{_color_for_value((min_value + max_value) / 2, min_value, max_value)}'/>",
            f"<rect x='{legend_x + 88}' y='{legend_y}' width='44' height='14' fill='{_color_for_value(max_value, min_value, max_value)}'/>",
            f"<text x='{legend_x}' y='{legend_y + 34}' class='map-note'>{escape(_format_value(min_value))}</text>",
            f"<text x='{legend_x + 132}' y='{legend_y + 34}' class='map-note' text-anchor='end'>{escape(_format_value(max_value))}</text>",
            "</svg>",
        ]
    )
    return "\n".join(elements)


def _coerce_chart_rows(
    df: pd.DataFrame,
    label_column: str | None,
    metric_column: str,
    max_rows: int,
) -> list[tuple[str, float]]:
    rows = []
    preview_df = df.head(max_rows)
    for row_index, row in preview_df.iterrows():
        raw_value: Any = row[metric_column]
        if pd.isna(raw_value):
            continue
        value = float(raw_value)
        if not math.isfinite(value):
            continue
        label = str(row[label_column]).strip() if label_column else f"Row {row_index + 1}"
        rows.append((label, value))
    return rows


def create_result_chart(
    results_df: pd.DataFrame,
    question: str,
    chart_spec: dict | None = None,
    output_dir: str | Path | None = None,
    max_rows: int = 20,
) -> dict:
    if results_df.empty:
        return {"path": None, "reason": "The SQL result is empty, so no chart was generated."}

    normalized_spec = normalize_chart_spec(results_df, question, chart_spec)
    chart_type = normalized_spec.get("type")
    label_column = normalized_spec.get("x")
    metric_column = normalized_spec.get("y")
    if not metric_column:
        return {"path": None, "reason": normalized_spec.get("reason")}

    if label_column == "row":
        label_column = None

    rows = _coerce_chart_rows(results_df, label_column, metric_column, max_rows)
    if not rows:
        return {"path": None, "reason": "No valid numeric values were available for chart generation."}

    chart_dir = Path(output_dir or PROJECT_ROOT / "outputs" / "charts")
    chart_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    chart_path = chart_dir / f"analysis_chart_{timestamp}.html"

    x_label = label_column or "row"
    if chart_type == "state_map":
        svg = _build_state_map_svg(rows, metric_column)
    else:
        svg = _build_svg_chart(rows, metric_column, chart_type)
    table_html = results_df.head(max_rows).to_html(index=False, escape=True, classes="data-table")
    title = normalized_spec.get("title") or "Analysis Chart"
    reason = normalized_spec.get("reason") or f"Generated a {chart_type} chart from {x_label} and {metric_column}."
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Analysis Chart</title>
  <style>
    body {{
      margin: 0;
      padding: 24px;
      background: #f6f7f9;
      color: #172026;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    main {{
      max-width: 1040px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #d9dee5;
      border-radius: 8px;
      padding: 20px;
    }}
    h1 {{
      margin: 0 0 8px;
      font-size: 20px;
      font-weight: 650;
    }}
    .meta {{
      margin: 0 0 18px;
      color: #53606c;
      font-size: 14px;
      line-height: 1.5;
    }}
    .chart-wrap {{
      overflow-x: auto;
      border: 1px solid #e1e5eb;
      border-radius: 8px;
      background: #ffffff;
    }}
    .chart-title {{
      font-size: 16px;
      font-weight: 650;
      fill: #172026;
    }}
    .axis, .zero-axis {{
      stroke: #c9d1da;
      stroke-width: 1;
    }}
    .zero-axis {{
      stroke-dasharray: 3 4;
    }}
    .bar {{
      fill: #2f6fed;
    }}
    .line-series {{
      fill: none;
      stroke: #2f6fed;
      stroke-width: 3;
    }}
    .line-dot {{
      fill: #ffffff;
      stroke: #2f6fed;
      stroke-width: 2;
    }}
    .state-label {{
      font-size: 14px;
      font-weight: 700;
    }}
    .state-value {{
      font-size: 11px;
      font-weight: 650;
    }}
    .map-note {{
      fill: #53606c;
      font-size: 12px;
    }}
    .label, .small-label {{
      fill: #4a5561;
      font-size: 12px;
    }}
    .value-label {{
      fill: #172026;
      font-size: 12px;
      font-weight: 600;
    }}
    .data-table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 18px;
      font-size: 13px;
    }}
    .data-table th, .data-table td {{
      border-bottom: 1px solid #e1e5eb;
      padding: 8px 10px;
      text-align: left;
    }}
    .data-table th {{
      background: #f0f3f7;
      font-weight: 650;
    }}
  </style>
</head>
<body>
  <main>
    <h1>{escape(title)}</h1>
    <p class="meta">
      Question: {escape(question)}<br>
      Chart: {escape(chart_type)} chart using <strong>{escape(x_label)}</strong> as the label and
      <strong>{escape(metric_column)}</strong> as the metric.<br>
      Reason: {escape(reason)}
    </p>
    <div class="chart-wrap">
      {svg}
    </div>
    {table_html}
  </main>
</body>
</html>
"""
    chart_path.write_text(html, encoding="utf-8")
    return {
        "path": str(chart_path),
        "type": chart_type,
        "x": x_label,
        "y": metric_column,
        "title": title,
        "row_count": len(rows),
        "reason": reason,
        "spec": normalized_spec,
    }
