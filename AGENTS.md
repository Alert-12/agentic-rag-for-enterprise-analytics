# Enterprise Analytics Copilot Agent Guide

## 1. Project definition

This repository is a Python prototype for enterprise knowledge Q&A and business analytics.
The verified current implementation includes five-way routing, multimodal RAG, FAISS retrieval
with lexical fallback, Text-to-SQL, SQLGlot safety validation, read-only DuckDB execution, at
most one SQL repair, chart/report generation, and retrieval evaluation.

LangGraph, persistent Human-in-the-loop (HITL), MCP servers/clients, and an Evaluation Agent are
upgrade targets. Do not describe them as implemented until the corresponding task is complete
and verified.

## 2. Important paths

- `app.py`: Streamlit Web App entry point and current in-process conversation state.
- `run_agent.py`: single-question CLI entry point.
- `src/agents/analytics_agent.py`: current routing, RAG/SQL orchestration, model calls, retries,
  error conversion, and unified result dictionary.
- `src/agents/charting.py`, `src/agents/reporting.py`: HTML chart and Markdown report artifacts.
- `src/rag/`: document loading, OCR/vision enrichment, chunking, FAISS/lexical retrieval,
  schema lookup, and retrieval evaluation.
- `src/sql/sandbox.py`, `src/sql/duckdb_manager.py`: SQL safety and DuckDB access.
- `src/data/prepare_olist_assets.py`: CSV-to-Parquet, semantic views, and schema catalog.
- `src/llm/qwen_client.py`: current OpenAI-compatible Qwen Chat client.
- `tests/`: current unit tests and retrieval evaluation datasets.
- `knowledge_base/docs/`: local enterprise-style knowledge sources.
- `docs/upgrade/`: repository audit, baseline, scope, decisions, and task status.

## 3. Verified commands

Run commands from the repository root. Prefer `.venv/bin/python` so execution does not depend on
shell activation.

### Environment setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Unit tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

### Python compilation

```bash
.venv/bin/python -m compileall -q app.py run_agent.py src tests
```

### Dependency consistency

```bash
.venv/bin/python -m pip check
```

### DuckDB smoke test

```bash
.venv/bin/python - <<'PY'
from src.data.prepare_olist_assets import prepare_olist_assets
from src.sql.duckdb_manager import initialize_duckdb
from src.sql.sandbox import run_sql

prepare_olist_assets()
initialize_duckdb()
print(run_sql("select count(*) as row_count from fact_orders"))
PY
```

### Offline Legacy retrieval evaluation

```bash
.venv/bin/python -m src.rag.evaluate_retrieval \
  --dataset tests/rag_eval_questions.json \
  --mode legacy \
  --top-k 3 \
  --output /tmp/ragagent-task00-legacy.json
```

### Embedding + FAISS evaluation (external API required)

```bash
.venv/bin/python -m src.rag.evaluate_retrieval \
  --dataset tests/rag_eval_questions.json \
  --mode vector \
  --top-k 3 \
  --output /tmp/ragagent-task00-vector.json
```

Do not run or report the Vector evaluation as passed without a configured Qwen Embedding key and
a successful command result. Never print the key.

### Application entry points

```bash
.venv/bin/python -m streamlit run app.py
.venv/bin/python run_agent.py
```

The repository currently has no configured formatter, linter, static type checker, or CI command.
Machine-global tools are not project gates. They may become gates only after a dedicated task adds
and verifies repository-owned configuration.

## 4. Security invariants

- Accept only one read-only `SELECT` statement.
- Every SQL statement must pass the existing SQLGlot validation in `src/sql/sandbox.py`.
- Execute every SQL statement through a read-only DuckDB connection.
- Do not bypass the semantic-object allowlist or permit external file/remote table functions.
- Allow at most one SQL repair attempt. Revalidate repaired SQL with the complete safety check
  before execution.
- Human-edited SQL must also pass the complete safety check before execution.
- An Agent must never autonomously perform database writes or other external side effects.
- Preserve the FAISS-to-lexical retrieval fallback.
- Never write secrets to code, logs, Graph State, tool results, traces, or evaluation artifacts.

## 5. Target architecture rules

### Services

- Extract core business capabilities as directly testable Python Services.
- Services must not depend on Streamlit, LangGraph, or MCP SDK types.
- Keep DataFrame use internal where useful; expose bounded, serializable contracts across layers.
- MCP may wrap Services but must not reimplement retrieval, SQL safety, or execution logic.

### LangGraph

- LangGraph owns state, nodes, deterministic conditional edges, interrupts, resume, and bounded
  retries. It does not replace domain Services.
- No open-ended Agent loop is allowed. Route verification and SQL repair limits must be explicit.
- Graph State must be serializable. Do not persist DataFrames, image bytes, MCP sessions, clients,
  database connections, or other non-serializable objects.

### Human-in-the-loop

- Trigger approval only when a deterministic risk policy requires it; do not approve every query.
- A rejected action must never execute.
- Edited SQL must re-enter full SQL safety validation.
- Show structured decision summaries, risks, SQL, and evidence; never expose private model reasoning.

### MCP

- MCP is a protocol adapter, not a business-logic layer.
- Expose only independently meaningful tools; do not mechanically convert every internal function.
- Tool inputs/outputs must be structured, validated, bounded in size, and serializable.
- An SQL execution tool must run validation itself and must not trust a client's prior validation.
- Keep a Local Adapter for direct tests and fallback.

### Evaluation

- Prefer deterministic and execution-based metrics for routes, tools, SQL, and security behavior.
- Keep `pass`, `fail`, `error`, and `skip` distinct.
- Use LLM-as-a-Judge only for dimensions that are difficult to compute deterministically; it is
  never the only safety gate.
- The Evaluation Agent may report results, failure categories, and recommendations only. It must
  not change production prompts, SQL safety rules, MCP permissions, or Golden Set expectations.
- Never report an unexecuted metric as verified.

## 6. Known refactoring risks

- `src/agents/analytics_agent.py` is about 1,448 lines and combines orchestration, model calls,
  retry policy, and error conversion.
- The unified result dictionary contains DataFrames, absolute local paths, and large context values;
  it is unsuitable as persistent Graph State or an MCP contract.
- Model calls depend on import-time global settings and lack dependency injection.
- Streamlit, data preparation, and DuckDB initialization are coupled at application startup.
- A RAG read can implicitly rebuild the index and call the external Embedding API.
- The current retrieval dataset lacks case IDs, negative cases, and real multimodal expectations.

These are documented risks. Do not fix them outside the task that explicitly authorizes the change.

## 7. Definition of done for every upgrade task

1. Read this file and the relevant `docs/upgrade/` documents.
2. Inspect the real source and tests involved; planning documents are not implementation evidence.
3. Keep the change set minimal and preserve unrelated user changes in a dirty worktree.
4. Run task-relevant tests and, when reasonably possible, the complete 46-test baseline suite.
5. Run the verified `compileall` command.
6. Run `pip check` when dependencies change.
7. Record external API tests that were not runnable; do not count them as passes.
8. Inspect the scoped Git diff and do not clean, format, stage, or commit unrelated changes.
9. Update `docs/upgrade/STATUS.md` only after required verification succeeds.
10. Report changed files, exact commands, numeric results, residual risks, and acceptance status.

“Tests passed” without the command and actual pass/fail/error/skip numbers is not a completion report.
