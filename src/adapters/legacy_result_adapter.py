from __future__ import annotations

from dataclasses import is_dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.schemas.common import dataclass_to_dict, safe_local_ref, to_json_value, truncate_text
from src.services.sql_service import SQLService


PATH_KEYS = {"path", "image_path", "chart_path", "report_path"}


def to_serializable_result(
    result: dict[str, Any],
    *,
    preview_limit: int = 20,
    max_text_length: int = 4_000,
) -> dict[str, Any]:
    """Create a bounded JSON-native view while leaving the internal result untouched."""
    return _convert(
        result,
        preview_limit=preview_limit,
        max_text_length=max_text_length,
        parent_key=None,
    )


def _convert(value, *, preview_limit: int, max_text_length: int, parent_key: str | None):
    if isinstance(value, pd.DataFrame):
        return SQLService.convert_dataframe(value, preview_limit=preview_limit).to_dict(
            max_text_length=max_text_length
        )
    if is_dataclass(value):
        return dataclass_to_dict(value, max_text_length=max_text_length)
    if isinstance(value, dict):
        return {
            str(key): _convert(
                item,
                preview_limit=preview_limit,
                max_text_length=max_text_length,
                parent_key=str(key),
            )
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [
            _convert(
                item,
                preview_limit=preview_limit,
                max_text_length=max_text_length,
                parent_key=parent_key,
            )
            for item in value
        ]
    if parent_key in PATH_KEYS and value:
        return safe_local_ref(str(value))
    if isinstance(value, str):
        # Path-looking strings are only rewritten for known path fields. SQL and prose remain intact.
        return truncate_text(value, max_text_length)
    if isinstance(value, Path):
        return safe_local_ref(value)
    return to_json_value(value, max_text_length=max_text_length)
