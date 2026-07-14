# Task 05 Native LangGraph Subgraphs

> Implemented and verified on 2026-07-14. Persistence, HITL, MCP, and Evaluation Agent are not part
> of this implementation.

## Main graph integration

The opt-in LangGraph runtime now routes `doc_qa` to a compiled document subgraph and
`sql_analysis` to a compiled SQL subgraph. Neither native branch calls `run_analysis()`, the runtime
dispatcher, or another route selector. The Task 04 Legacy Bridge graph remains available only as the
explicit `build_legacy_compat_graph()` baseline/debug surface.

Dependencies are passed to `build_analytics_graph(services=..., generation=...)`. The compiled Graph
captures them in node closures; Service instances and model clients never enter State.

## Document QA subgraph

```text
prepare query -> retrieve documents -> evaluate retrieval
  sufficient -> generate grounded answer -> verify citations -> finalize
  insufficient/error -> abstain -> finalize
```

- `doc_prepare_query` reuses the Legacy contextual-query function and bounded conversation formatter.
- `doc_retrieve_documents` calls `KnowledgeService.search()` exactly once. FAISS remains the Service
  primary path and lexical TF-IDF remains its fallback.
- `doc_evaluate_retrieval` only distinguishes evidence present, empty evidence, and retrieval error.
  No new score threshold was invented.
- `doc_generate_grounded_answer` calls the shared `GenerationService` only when evidence exists.
- `doc_abstain` distinguishes empty evidence from retrieval failure and never retries retrieval.
- `doc_verify_citations` creates bounded evidence references and verifies source/document/chunk IDs
  against retrieved hits. Missing pages stay absent; it does not claim the model explicitly selected
  a chunk.
- `doc_finalize` returns compatibility fields, retrieval metadata, citations, warnings, branch status,
  and structured errors.

Document hit text is limited to 1,200 characters per State item and citations are limited to five.
Full prompts, retriever objects, internal paths, and the full knowledge base are not stored.

## SQL analysis subgraph

```text
prepare -> business rules -> schema -> generate -> validate -> risk -> execute
  success -> summarize -> chart -> report -> finalize
  first execution failure -> repair once -> revalidate -> execute once
  any blocking failure -> finalize error -> finalize
```

- Business rules use `KnowledgeService`; failure is degradable and recorded.
- Schema uses `SchemaService`; an error or empty view-layer result blocks generation.
- SQL generation uses the shared GenerationService with the already retrieved evidence and Schema.
- Validation calls `SQLService.validate_sql()` and therefore the existing SQLGlot implementation.
- Risk metadata maps deterministic validation fields. It does not interrupt execution in Task 05.
- Execution calls `SQLService.execute_readonly_sql()`, which validates again and uses the existing
  read-only DuckDB executor.
- Only an initial execution failure can enter `sql_repair_once`. The counter is incremented before
  generation; repaired SQL must pass `sql_revalidate_repair` before `sql_execute_repaired`.
- The repaired execution has no edge back to repair. `sql_repair_count <= 1` is structurally enforced.
- Summary, chart, and report failures are degradable. Successful tabular data remains available.

Graph State stores `TabularResult.to_dict()` only. A bounded DataFrame may be reconstructed inside a
single node for existing summary/chart/report functions, but is discarded before the node returns.

## Shared GenerationService

`src/services/generation_service.py` is a thin facade over the existing functions in
`analytics_agent.py`. The original Prompt strings remain the single source used by Legacy and Graph.
The functions now accept optional pre-retrieved document/Schema inputs and an injectable chat client.
Legacy callers omit those arguments and retain their old behavior; native nodes pass them to avoid a
second retrieval. Ordinary tests inject `FakeGeneration` or a fake chat callable and never call Qwen.

The GenerationService does not route, validate SQL, execute SQL, retry, or create an Agent loop.

## State, errors, and trace

Task 05 activates fields for document query, retrieval method/fallback/status, business-rule hits,
Schema hits, SQL validation/execution/preview/repair/risk, citations, artifact references, warnings,
model-call labels, and `branch_status` (`full_success`, `partial_success`, `blocked`, or `error`).

Every node reuses Task 04 `run_traced()`. Details are limited to counts, boolean status, risk,
repair count, fallback use, and artifact presence. Trace does not contain full prompts, documents,
tabular rows, private reasoning, traceback, or secrets.

## Deferred Task 06 integration

The SQL risk node exposes `approval_required`, risk level, warnings, and referenced objects, but
`hitl_enforced=false`. Task 06 may add a deterministic conditional edge after risk assessment and a
checkpointer/interrupt lifecycle. It must revalidate edited SQL and must not change the bounded repair
path. No checkpointer, persistence, approve/edit/reject, or resume behavior exists yet.
