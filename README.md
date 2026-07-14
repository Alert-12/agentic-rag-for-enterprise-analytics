# Enterprise Analytics Copilot

An enterprise-style analytics assistant built with multimodal RAG, safe Text-to-SQL, DuckDB,
structured Python Services, and native LangGraph workflows.

The project uses the public Olist ecommerce dataset and a local enterprise-style knowledge base to
demonstrate two core capabilities:

- grounded knowledge Q&A for KPIs, terminology, policies, and business rules;
- natural-language analytics with Schema retrieval, guarded SQL generation, read-only execution,
  charts, reports, and business summaries.

Version `v2.0.0` completes the architecture upgrade through Task 05. Existing Streamlit and CLI
behavior remains compatible, while an opt-in LangGraph runtime provides native document-QA and
SQL-analysis subgraphs.

## Highlights

- Five-way routing: `general`, `doc_qa`, `sql_analysis`, `clarification_needed`, `out_of_scope`
- Markdown, PDF, scanned-PDF, and image ingestion with source/page/modality metadata
- Embedding + FAISS retrieval with local lexical fallback
- Independently testable Knowledge, Schema, SQL, Reporting, and Generation Services
- Native LangGraph document-QA and SQL-analysis subgraphs with bounded execution paths
- SQLGlot validation, semantic allowlist, dangerous table-function rejection, and read-only DuckDB
- At most one SQL repair, followed by complete safety revalidation
- JSON-native Graph State and bounded Trace without DataFrames, clients, connections, or secrets
- HTML chart and Markdown report generation
- Versioned 53-case Golden Set with Legacy, Skeleton, and Native baseline comparison
- 159 deterministic unit tests that do not require paid model calls

## Architecture

```mermaid
flowchart TD
    UI["Streamlit / CLI"] --> DEFAULT["Legacy Agent - default runtime"]
    UI --> OPTIN["LangGraph - explicit opt-in"]
    DEFAULT --> SERVICES["Domain Services"]
    OPTIN --> ROUTER["Five-way router"]
    ROUTER --> STATIC["General / Clarification / Out-of-scope"]
    ROUTER --> DOC["Native Document-QA Subgraph"]
    ROUTER --> SQL["Native SQL-Analysis Subgraph"]
    DOC --> SERVICES
    SQL --> SERVICES
    SERVICES --> KNOWLEDGE["KnowledgeService"]
    SERVICES --> SCHEMA["SchemaService"]
    SERVICES --> SQLSERVICE["SQLService"]
    SERVICES --> REPORTING["ReportingService"]
    KNOWLEDGE --> RAG["FAISS + lexical fallback"]
    SCHEMA --> CATALOG["Semantic Schema Catalog"]
    SQLSERVICE --> GUARD["SQLGlot + read-only DuckDB"]
    REPORTING --> ARTIFACTS["Chart + Markdown report"]
```

The released product entry points still use the Legacy Agent by default. This keeps UI behavior
stable while native Graph execution is validated incrementally. The frozen Task 04 Bridge graph is
available only for baseline/debug comparison; native document and SQL branches do not call the
complete Legacy workflow or perform a second route decision.

## Native LangGraph Workflows

### Document Q&A

```text
prepare query -> retrieve documents once -> evaluate retrieval
  sufficient -> generate grounded answer -> verify citations -> finalize
  empty/error -> abstain with a structured reason -> finalize
```

The subgraph calls `KnowledgeService` once, preserves FAISS plus lexical fallback, distinguishes an
empty result from retrieval failure, bounds evidence stored in State, and emits safe source
references without local absolute paths.

### SQL Analysis

```text
prepare -> business rules -> Schema -> generate -> validate -> risk -> execute
  success -> summarize -> chart -> report -> finalize
  execution failure -> repair once -> revalidate -> execute once -> finalize
```

Only the initial execution-failure branch can reach repair. Validation failures never enter repair,
repaired SQL must pass the complete safety check again, and the second execution has no edge back to
repair.

## Service and Data Contracts

| Service | Responsibility |
| --- | --- |
| `KnowledgeService` | Vector retrieval, lexical fallback, safe hits, structured errors |
| `SchemaService` | Semantic Schema lookup without SQL generation |
| `SQLService` | SQL validation, read-only execution, bounded tabular conversion |
| `ReportingService` | Chart/report generation with degradable failures |
| `GenerationService` | Injectable facade over existing answer, SQL, summary, and report Prompts |

Serializable dataclass contracts live under `src/schemas/`. DataFrames remain in the Legacy internal
result where the UI needs them; Graph and future protocol boundaries use bounded JSON-native results.
Timestamp, Decimal, NumPy values, NaN/NaT, dates, empty results, long text, and local references have
explicit serialization behavior.

## SQL Safety Invariants

Every executable SQL statement must:

1. parse through the existing SQLGlot sandbox;
2. contain exactly one read-only `SELECT`;
3. reference only allowlisted semantic objects;
4. avoid external files, remote scans, extension databases, and dangerous DuckDB table functions;
5. execute through a read-only DuckDB connection;
6. pass validation inside `SQLService.execute_readonly_sql()` even if validated earlier;
7. pass the same complete validation after model repair or future human editing.

The system never performs an autonomous database write. Summary, chart, or report failure cannot
discard a successful tabular result.

## Knowledge Ingestion and Retrieval

Knowledge sources live under `knowledge_base/docs/`.

| Format | Ingestion behavior | Preserved metadata |
| --- | --- | --- |
| `.md` | Markdown section and semantic text splitting | source, title, section |
| `.pdf` | Native extraction; low-text pages rendered for OCR/vision | source, page, block type |
| Images | Sidecar caption, local OCR, or optional vision description | source, modality, method |

Low-text PDF pages can be rendered with Poppler or pypdfium2. Local Tesseract is used when available;
optional Qwen-VL enrichment is disabled by default to prevent unexpected cost. Unresolved content is
retained with `requires_human_review` rather than silently discarded.

Build or refresh the FAISS index after changing knowledge files:

```bash
.venv/bin/python -m src.rag.build_doc_index
```

The retriever checks source fingerprints, model, chunking, ingestion configuration, and index Schema
version before reusing an index.

## Routing and Compatibility

| Route | Purpose |
| --- | --- |
| `general` | Identity, greeting, and capability questions |
| `doc_qa` | KPI, terminology, policy, and business-rule questions |
| `sql_analysis` | Questions requiring structured-data analysis |
| `clarification_needed` | Ambiguous requests missing metric, dimension, or time context |
| `out_of_scope` | Unsafe or unsupported requests |

Route verification is bounded. High-confidence, rule-valid decisions are accepted directly;
low-confidence or invalid decisions receive at most one independent verification. Unresolved
disagreement returns clarification instead of entering retrieval or SQL execution.

## Quick Start

```bash
git clone https://github.com/Alert-12/agentic-rag-for-enterprise-analytics.git
cd agentic-rag-for-enterprise-analytics
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Configure Qwen Chat and Embedding access in `.env`. Vision is optional and remains disabled unless
`RAG_ENABLE_VISION=true` is set. Never commit `.env`. The verified environment uses Python `3.13.7`.

### Existing product entry points

Streamlit:

```bash
.venv/bin/python -m streamlit run app.py
```

CLI:

```bash
.venv/bin/python run_agent.py
```

Both retain Legacy runtime behavior in v2.0.0.

### Deterministic native Graph smoke

```bash
.venv/bin/python -m src.graph.cli \
  --question "GMV 是什么？" \
  --offline-smoke doc_qa

.venv/bin/python -m src.graph.cli \
  --question "按州统计 GMV" \
  --offline-smoke sql_analysis
```

These fixtures exercise native topology without Qwen. Programmatic callers may explicitly select
`runtime="langgraph"` or set `AGENT_RUNTIME=langgraph`; real Services may then call the configured
external model.

## Evaluation

### Golden Set

`evals/golden/v1/` contains 53 cases:

| Category | Cases |
| --- | ---: |
| Document Q&A | 11 |
| SQL analysis | 15 |
| Conversation | 8 |
| Clarification | 7 |
| Out of scope | 5 |
| Security | 7 |

All 15 SQL reference cases were verified through SQLService safety checks and read-only execution.

```bash
.venv/bin/python -m src.evaluation.cli validate-dataset
.venv/bin/python -m src.evaluation.cli verify-ground-truth
```

### Offline Baseline Comparison

| Target | PASS | FAIL | ERROR | SKIP | NOT_RUN |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy | 36 | 17 | 0 | 0 | 0 |
| LangGraph Skeleton | 36 | 17 | 0 | 0 | 0 |
| LangGraph Native | 36 | 17 | 0 | 0 | 0 |

Legacy-to-Native status differences: **0/53**. The 17 existing failures remain visible baseline
limitations rather than being hidden by rewritten expectations. Offline fixtures do not represent
live LLM answer quality; the online Native baseline was not run for this release.

```bash
.venv/bin/python -m src.evaluation.cli run-baseline \
  --target langgraph-native \
  --mode offline \
  --output /tmp/langgraph-native-baseline
```

### Retrieval Metrics

| Retriever | Hit@1 | Hit@3 | MRR |
| --- | ---: | ---: | ---: |
| Legacy lexical | 59.26% | 77.78% | 67.90% |
| Embedding + FAISS | 88.89% | 96.30% | 91.98% |

Vector metrics require Qwen Embedding access and were measured separately from offline unit and
Golden Set checks.

## Validation Status

```bash
.venv/bin/python -m compileall .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip check
```

- Python: `3.13.7`
- LangGraph: `1.2.9`
- Unit tests: **159 passed, 0 failed, 0 errors, 0 skipped**
- SQL Ground Truth: **15/15 passed**
- Golden Set: **53/53 structurally valid**
- Legacy/Skeleton/Native status differences: **0**
- External Qwen calls during Task 05 release validation: **none**

## Project Structure

```text
app.py                         Streamlit entry point
run_agent.py                   Legacy-compatible CLI entry point
src/agents/                    Legacy orchestration, charting, reporting
src/adapters/                  Legacy serializable-result adapter
src/evaluation/                Golden Set and baseline runners
src/graph/                     LangGraph State, nodes, runner, subgraphs
src/rag/                       Ingestion, enrichment, indexing, retrieval
src/schemas/                   JSON-serializable contracts
src/services/                  Domain Services
src/sql/                       SQLGlot sandbox and DuckDB execution
tests/                         159 deterministic tests
evals/                         Golden Set and baseline artifacts
docs/upgrade/                  Audit, ADRs, architecture, parity, status
knowledge_base/docs/           Enterprise-style knowledge sources
```

## Current Limitations

- Streamlit and the existing CLI have not yet cut over to LangGraph.
- There is no checkpointer, persistence, interrupt, approve/edit/reject flow, or resume behavior;
  `thread_id` is correlation metadata only.
- SQL risk metadata exists, but `hitl_enforced=false` in Task 05.
- There is no remote result store; Legacy internal results retain DataFrames and local paths for UI
  compatibility, while Graph State stores bounded previews.
- Some modules still use import-time settings, and retrieval may rebuild a stale index implicitly.
- The multimodal benchmark needs more representative PDF/image questions and negative cases.
- MCP servers/clients and an Evaluation Agent are not implemented.

## Roadmap

- **Next — Task 06:** checkpoint persistence, thread recovery, and Human-in-the-loop approval,
  editing, and rejection
- Task 07–10: MCP contracts, Knowledge/Analytics servers, client, and controlled cutover
- Task 11–13: evaluation core, reporting-only Evaluation Agent, and CI regression gates
- Task 14: UI trace/approval presentation, demo integration, and final documentation

The Evaluation Agent will be reporting-only. It must not autonomously change production Prompts,
SQL safety rules, Golden Set expectations, or tool permissions.

## Documentation

- [Upgrade status](docs/upgrade/STATUS.md)
- [Repository audit](docs/upgrade/REPO_AUDIT.md)
- [Service architecture](docs/upgrade/SERVICE_ARCHITECTURE.md)
- [LangGraph architecture](docs/upgrade/LANGGRAPH_ARCHITECTURE.md)
- [Native subgraphs](docs/upgrade/LANGGRAPH_SUBGRAPHS.md)
- [Native parity report](docs/upgrade/LANGGRAPH_NATIVE_PARITY.md)
- [Evaluation dataset](docs/upgrade/EVALUATION_DATASET.md)
- [Architecture decisions](docs/upgrade/DECISIONS.md)
- [Demo script](docs/demo_script.md)
- [Interview Q&A](docs/interview_qa.md)

## Release

- Current release: [`v2.0.0`](https://github.com/Alert-12/agentic-rag-for-enterprise-analytics/releases/tag/v2.0.0)
