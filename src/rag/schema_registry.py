from __future__ import annotations

import json
import re
from pathlib import Path

from src.config import settings


def _tokenize(text: str) -> set[str]:
    normalized = text.lower()
    ascii_tokens = re.findall(r"[a-z0-9_]+", normalized)
    cjk_tokens = re.findall(r"[\u4e00-\u9fff]{1,4}", normalized)
    return set(ascii_tokens + cjk_tokens)


def load_schema_catalog() -> list[dict]:
    metadata_path = Path(settings.processed_data_dir) / "metadata" / "schema_catalog.json"
    if not metadata_path.exists():
        return []
    return json.loads(metadata_path.read_text(encoding="utf-8"))


def search_schema(
    query: str,
    top_k: int = 3,
    *,
    allowed_layers: set[str] | None = None,
    prefer_view_layer: bool = False,
) -> list[dict]:
    catalog = load_schema_catalog()
    if not catalog:
        return []

    if allowed_layers:
        catalog = [table for table in catalog if table["layer"] in allowed_layers]
    if not catalog:
        return []

    query_terms = _tokenize(query)
    scored = []
    for table in catalog:
        haystack = " ".join(
            [
                table["name"],
                table["layer"],
                table["description"],
                *table["business_questions"],
                *[column["name"] for column in table["columns"]],
            ]
        )
        terms = _tokenize(haystack)
        score = len(query_terms & terms)
        if prefer_view_layer and table["layer"] == "view":
            score += 100
        if score > 0:
            scored.append((score, table))

    if not scored:
        scored = [(1, table) for table in catalog[:top_k]]

    scored.sort(key=lambda item: item[0], reverse=True)
    return [table for _, table in scored[:top_k]]


def render_schema_context(
    query: str,
    top_k: int = 3,
    *,
    allowed_layers: set[str] | None = None,
    prefer_view_layer: bool = False,
) -> str:
    results = search_schema(
        query=query,
        top_k=top_k,
        allowed_layers=allowed_layers,
        prefer_view_layer=prefer_view_layer,
    )
    if not results:
        return "No schema metadata available."

    blocks = []
    for table in results:
        blocks.append(
            "\n".join(
                [
                    f"Table: {table['name']}",
                    f"Layer: {table['layer']}",
                    f"Description: {table['description']}",
                    f"Columns: {', '.join(column['name'] for column in table['columns'][:20])}",
                    f"Questions: {', '.join(table['business_questions'])}",
                ]
            )
        )
    return "\n\n".join(blocks)
