# LangGraph Architecture after Task 05

> Task 04 established the shell; Task 05 replaced its document and SQL bridge branches with native
> subgraphs. Product default remains Legacy.

## Scope

The opt-in Graph now contains compiled document-QA and SQL-analysis subgraphs. It still does **not**
add persistence, a checkpointer, HITL, MCP, or an Evaluation Agent.

The product entry points (`app.py` and `run_agent.py`) still call the Legacy Agent. The shared
dispatcher also defaults to `legacy`; `runtime="langgraph"` or `AGENT_RUNTIME=langgraph` is required
to select the new path. Invoking `python -m src.graph.cli` is an explicit Graph-only developer entry.

## Main graph

```mermaid
flowchart TD
    START --> N["normalize_input"]
    N --> R["route_question"]
    R --> V["validate_route"]
    V -->|general| G["answer_general"]
    V -->|doc_qa| D["doc_qa_subgraph"]
    V -->|sql_analysis| S["sql_analysis_subgraph"]
    V -->|clarification_needed| C["request_clarification"]
    V -->|out_of_scope| O["reject_out_of_scope"]
    G --> Q["quality_gate"]
    D --> Q
    S --> Q
    C --> Q
    O --> Q
    Q --> F["finalize_result"]
    F --> END
```

The main graph is finite and has no interrupt or checkpointer. The SQL subgraph explicitly contains
one repair node and a repaired-execution path with no edge back to repair.

The exact compiled Mermaid export is stored in `docs/upgrade/langgraph_main_graph.mmd`.

## State contract

`AnalyticsGraphState` is a `TypedDict` with an explicit `state_version`. It contains IDs, bounded
conversation turns, route decision data, reserved document/SQL/result fields, structured trace,
structured errors, and the final serializable result. The initializer creates only JSON-native
values and verifies them with `json.dumps(..., allow_nan=False)`.

State intentionally excludes:

- DataFrame and NumPy/Pandas runtime objects;
- database connections, retrievers, clients, and Service instances;
- image/file bytes and arbitrary exception objects;
- raw full prompts, secrets, and absolute local paths.

Task 04 defines `thread_id` as a correlation field only. It does not claim save/resume semantics;
those require the Task 06 checkpointer.

## Trace

Each node appends one bounded event with `node`, `status`, UTC timestamp, duration, and small JSON
details. Trace details do not include the question, conversation, prompts, document bodies, SQL
results, exceptions, or model reasoning. Node failures are mapped to `StructuredError` and the graph
continues through the quality gate to a compatible failure result.

## Native branches and compatibility graph

The default Graph builder sends document and SQL routes directly to native subgraphs. They call Task
02 Services and the shared GenerationService; they do not call `run_analysis()` or reroute. The
Legacy Bridge still supplies the existing safe router and static compatibility results. Its execution
method is referenced only by `build_legacy_compat_graph()` for the frozen Task 04 baseline/debug path.

## Runtime usage

```bash
# Deterministic native subgraph smoke
.venv/bin/python -m src.graph.cli --question "GMV 是什么？" --offline-smoke doc_qa
.venv/bin/python -m src.graph.cli --question "按州统计 GMV" --offline-smoke sql_analysis

# Programmatic runtime selection; default remains legacy
AGENT_RUNTIME=langgraph .venv/bin/python -c \
  'from src.graph import run_with_runtime; print(run_with_runtime("你是谁"))'
```

The second command may call the configured external model. The `--stub-route` option is only a
developer smoke fixture and does not pretend to test online answer quality.

## Task 06 handoff

Task 06 should attach checkpoint persistence and deterministic HITL after SQL risk assessment. It
must keep State JSON-native, revalidate edited SQL, prevent rejected execution, and preserve the
single repair limit. See `LANGGRAPH_SUBGRAPHS.md` for the exact integration point.
