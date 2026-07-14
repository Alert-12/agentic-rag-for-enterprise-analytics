from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, fields, is_dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any


DEFAULT_MAX_TEXT_LENGTH = 4_000


def sanitize_error_message(value: str, max_length: int = 500) -> str:
    message = truncate_text(value, max_length)
    message = re.sub(r"(?i)(api[_-]?key|token|password)\s*[=:]\s*[^\s,;]+", r"\1=[REDACTED]", message)
    message = re.sub(r"\bsk-[A-Za-z0-9_-]{8,}\b", "[REDACTED]", message)
    message = re.sub(r"(?<![\w:])/(?:[^/\s]+/)*[^/\s:]+", "[local path]", message)
    return message


def truncate_text(value: str, max_length: int = DEFAULT_MAX_TEXT_LENGTH) -> str:
    if len(value) <= max_length:
        return value
    if max_length <= 3:
        return value[:max_length]
    return value[: max_length - 3].rstrip() + "..."


def safe_local_ref(value: str | Path | None, namespace: str = "local") -> str | None:
    """Return a non-portable local reference without exposing its absolute path."""
    if value is None:
        return None
    path = Path(str(value))
    name = path.name or "artifact"
    return f"{namespace}://{name}"


def to_json_value(value: Any, *, max_text_length: int = DEFAULT_MAX_TEXT_LENGTH) -> Any:
    """Convert common pandas/DuckDB values to JSON-native, bounded values."""
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return truncate_text(value, max_text_length)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Path):
        return safe_local_ref(value)
    if isinstance(value, dict):
        return {
            str(key): to_json_value(item, max_text_length=max_text_length)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [to_json_value(item, max_text_length=max_text_length) for item in value]
    if is_dataclass(value):
        return dataclass_to_dict(value, max_text_length=max_text_length)

    # NumPy scalars expose item(); pandas Timestamp exposes isoformat().
    item_method = getattr(value, "item", None)
    if callable(item_method):
        try:
            item = item_method()
            if item is not value:
                return to_json_value(item, max_text_length=max_text_length)
        except (TypeError, ValueError):
            pass
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        try:
            return isoformat()
        except (TypeError, ValueError):
            pass

    # Avoid serializing exception objects, tracebacks, or arbitrary object reprs.
    if isinstance(value, BaseException):
        return {
            "type": type(value).__name__,
            "message": sanitize_error_message(str(value), min(max_text_length, 500)),
        }
    return truncate_text(str(value), max_text_length)


def dataclass_to_dict(value: Any, *, max_text_length: int = DEFAULT_MAX_TEXT_LENGTH) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for model_field in fields(value):
        if model_field.metadata.get("serialize") is False:
            continue
        result[model_field.name] = to_json_value(
            getattr(value, model_field.name),
            max_text_length=max_text_length,
        )
    return result


class SerializableModel:
    def to_dict(self, *, max_text_length: int = DEFAULT_MAX_TEXT_LENGTH) -> dict[str, Any]:
        return dataclass_to_dict(self, max_text_length=max_text_length)

    def to_json(self, *, max_text_length: int = DEFAULT_MAX_TEXT_LENGTH) -> str:
        return json.dumps(
            self.to_dict(max_text_length=max_text_length),
            ensure_ascii=False,
            allow_nan=False,
        )


@dataclass(slots=True)
class StructuredError(SerializableModel):
    code: str
    message: str
    retryable: bool = False
    stage: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_exception(
        cls,
        code: str,
        exc: BaseException,
        *,
        stage: str | None = None,
        retryable: bool = False,
        public_message: str | None = None,
    ) -> "StructuredError":
        return cls(
            code=code,
            message=sanitize_error_message(public_message or str(exc), 500),
            retryable=retryable,
            stage=stage,
            details={"exception_type": type(exc).__name__},
        )
