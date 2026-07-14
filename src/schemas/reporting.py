from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.schemas.analytics import TabularResult
from src.schemas.common import SerializableModel, StructuredError


@dataclass(slots=True)
class ArtifactReference(SerializableModel):
    kind: str
    ref: str | None
    media_type: str | None = None
    internal_path: str | None = field(default=None, repr=False, metadata={"serialize": False})


@dataclass(slots=True)
class ReportingResult(SerializableModel):
    summary: str | None = None
    data: TabularResult | None = None
    chart_spec: dict[str, Any] | None = None
    chart_ref: ArtifactReference | None = None
    report_ref: ArtifactReference | None = None
    report_markdown: str | None = None
    warnings: list[str] = field(default_factory=list)
    error: StructuredError | None = None
    internal_chart: dict[str, Any] | None = field(
        default=None,
        repr=False,
        metadata={"serialize": False},
    )
    internal_report: dict[str, Any] | None = field(
        default=None,
        repr=False,
        metadata={"serialize": False},
    )
