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


class FakeKnowledgeService:
    def __init__(self, response=None, *, raises=None):
        self.response = response or KnowledgeSearchResult(ok=True, hits=[knowledge_hit()])
        self.raises = raises
        self.calls = []

    def search(self, request):
        self.calls.append(request)
        if self.raises:
            raise self.raises
        return self.response


class FakeSchemaService:
    def __init__(self, response=None, *, raises=None):
        self.response = response or SchemaLookupResult(ok=True, objects=[schema_object()])
        self.raises = raises
        self.calls = []

    def lookup(self, request):
        self.calls.append(request)
        if self.raises:
            raise self.raises
        return self.response


class FakeGeneration:
    def __init__(self, **overrides):
        self.overrides = overrides
        self.calls = []

    def _value(self, method, default, kwargs):
        self.calls.append((method, kwargs))
        value = self.overrides.get(method, default)
        if isinstance(value, BaseException):
            raise value
        return value

    def generate_grounded_answer(self, **kwargs):
        return self._value("generate_grounded_answer", "基于证据的回答。", kwargs)

    def generate_sql_draft(self, **kwargs):
        return self._value("generate_sql_draft", "SELECT count(*) AS order_count FROM fact_orders", kwargs)

    def repair_sql_draft(self, **kwargs):
        return self._value("repair_sql_draft", "SELECT 1 AS repaired FROM fact_orders LIMIT 1", kwargs)

    def summarize_sql_result(self, **kwargs):
        return self._value("summarize_sql_result", "查询结果摘要。", kwargs)

    def recommend_chart(self, **kwargs):
        return self._value("recommend_chart", {
            "type": "bar", "x": "state", "y": "gmv", "title": "GMV", "reason": "test"
        }, kwargs)

    def generate_narrative_report(self, **kwargs):
        return self._value("generate_narrative_report", "报告正文。", kwargs)


def knowledge_hit(**overrides):
    values = {
        "chunk_id": "chunk-1",
        "document_id": "doc-1",
        "source_name": "kpi.md",
        "source_ref": "knowledge://kpi.md",
        "title": "KPI",
        "section": "GMV",
        "page": None,
        "modality": "text",
        "block_type": "paragraph",
        "score": 0.9,
        "text": "GMV 是订单商品金额。",
        "metadata": {},
    }
    values.update(overrides)
    return KnowledgeHit(**values)


def schema_object():
    return SchemaObject(
        name="fact_orders",
        columns=[SchemaColumn(name="order_id", data_type="VARCHAR")],
        description="订单事实表",
        business_rules=["只读语义视图"],
        source="schema_catalog",
        metadata={"layer": "view"},
    )


def make_sql_service(*, executor=None, validator=None):
    return SQLService(
        validator=validator or (lambda sql: {
            "ok": sql.strip().lower().startswith(("select", "with")),
            "reason": "" if sql.strip().lower().startswith(("select", "with")) else "unsafe",
            "referenced_tables": ["fact_orders"],
        }),
        executor=executor or (lambda sql: pd.DataFrame({"state": ["SP"], "gmv": [10.0]})),
    )


def make_services(*, knowledge=None, schema=None, sql=None, reporting=None):
    return ServiceContainer(
        knowledge=knowledge or FakeKnowledgeService(),
        schema=schema or FakeSchemaService(),
        sql=sql or make_sql_service(),
        reporting=reporting or ReportingService(
            chart_creator=lambda **kwargs: {"path": "/tmp/native-chart.html", **(kwargs.get("chart_spec") or {})},
            report_creator=lambda **kwargs: {"path": "/tmp/native-report.md", "content": kwargs.get("report_text")},
        ),
    )
