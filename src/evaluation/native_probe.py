from __future__ import annotations

import pandas as pd

from src.schemas import (
    KnowledgeHit,
    KnowledgeSearchResult,
    SchemaColumn,
    SchemaLookupResult,
    SchemaObject,
)
from src.services import ReportingService, SQLService, ServiceContainer


class _Knowledge:
    def search(self, request):
        return KnowledgeSearchResult(ok=True, hits=[KnowledgeHit(
            chunk_id="offline-probe-chunk",
            document_id="offline-probe-document",
            source_name="offline-probe.md",
            source_ref="knowledge://offline-probe.md",
            title="Offline probe",
            section=None,
            page=None,
            modality="text",
            block_type="paragraph",
            score=1.0,
            text="Deterministic offline probe evidence.",
        )])


class _Schema:
    def lookup(self, request):
        return SchemaLookupResult(ok=True, objects=[SchemaObject(
            name="fact_orders",
            columns=[SchemaColumn(name="order_id", data_type="VARCHAR")],
            description="Offline probe schema",
            source="schema_catalog",
            metadata={"layer": "view"},
        )])


class OfflineNativeGeneration:
    def generate_grounded_answer(self, **kwargs):
        return "Offline fixture grounded answer."

    def generate_sql_draft(self, **kwargs):
        return "SELECT count(*) AS order_count FROM fact_orders"

    def repair_sql_draft(self, **kwargs):
        return "SELECT count(*) AS order_count FROM fact_orders"

    def summarize_sql_result(self, **kwargs):
        return "Offline fixture SQL summary."

    def recommend_chart(self, **kwargs):
        return {"type": "bar", "x": "label", "y": "value", "title": "Probe", "reason": "fixture"}

    def generate_narrative_report(self, **kwargs):
        return "Offline fixture report."


def build_offline_native_dependencies():
    services = ServiceContainer(
        knowledge=_Knowledge(),
        schema=_Schema(),
        sql=SQLService(
            validator=lambda sql: {
                "ok": sql.strip().lower().startswith("select"),
                "reason": "",
                "referenced_tables": ["fact_orders"],
            },
            executor=lambda sql: pd.DataFrame({"label": ["orders"], "value": [99441]}),
        ),
        reporting=ReportingService(
            chart_creator=lambda **kwargs: {"path": "/tmp/offline-native-chart.html"},
            report_creator=lambda **kwargs: {"path": "/tmp/offline-native-report.md", "content": "fixture"},
        ),
    )
    return services, OfflineNativeGeneration()
