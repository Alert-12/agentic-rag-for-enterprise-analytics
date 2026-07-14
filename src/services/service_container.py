from __future__ import annotations

from dataclasses import dataclass

from src.services.knowledge_service import KnowledgeService
from src.services.reporting_service import ReportingService
from src.services.schema_service import SchemaService
from src.services.sql_service import SQLService


@dataclass(slots=True)
class ServiceContainer:
    knowledge: KnowledgeService
    schema: SchemaService
    sql: SQLService
    reporting: ReportingService


def build_services(settings_obj=None, **overrides) -> ServiceContainer:
    """Build injectable services without initializing retrievers or databases."""
    if settings_obj is None:
        from src.config import settings as settings_obj

    from src.agents.charting import create_result_chart
    from src.agents.reporting import create_analysis_report
    from src.rag.doc_index import load_documents, naive_retrieve, vector_retrieve
    from src.rag.schema_registry import search_schema
    from src.sql.sandbox import lint_sql, run_sql

    return ServiceContainer(
        knowledge=overrides.get("knowledge") or KnowledgeService(
            vector_retriever=overrides.get("vector_retriever", vector_retrieve),
            document_loader=overrides.get("document_loader", load_documents),
            lexical_retriever=overrides.get("lexical_retriever", naive_retrieve),
            docs_dir=settings_obj.docs_dir,
        ),
        schema=overrides.get("schema") or SchemaService(
            retriever=overrides.get("schema_retriever", search_schema),
        ),
        sql=overrides.get("sql") or SQLService(
            validator=overrides.get("sql_validator", lint_sql),
            executor=overrides.get("sql_executor", run_sql),
        ),
        reporting=overrides.get("reporting") or ReportingService(
            chart_creator=overrides.get("chart_creator", create_result_chart),
            report_creator=overrides.get("report_creator", create_analysis_report),
        ),
    )
