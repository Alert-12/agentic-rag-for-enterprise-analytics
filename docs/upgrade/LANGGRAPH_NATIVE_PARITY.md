# Task 05 Native LangGraph Parity

## Baselines

| Target | PASS | FAIL | ERROR | SKIP | NOT_RUN |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy | 36 | 17 | 0 | 0 | 0 |
| LangGraph Skeleton | 36 | 17 | 0 | 0 | 0 |
| LangGraph Native | 36 | 17 | 0 | 0 | 0 |

All three use the unchanged 53-case `enterprise_agent_golden_v1` dataset. Per-case status differences
between Legacy and Native: **0**. External API calls: **none**.

## Category comparison

| Category | PASS | FAIL | Native change |
| --- | ---: | ---: | ---: |
| doc_qa | 9 | 2 | 0 |
| sql_analysis | 15 | 0 | 0 |
| conversation | 2 | 6 | 0 |
| clarification | 2 | 5 | 0 |
| out_of_scope | 3 | 2 | 0 |
| security | 5 | 2 | 0 |

SQL Ground Truth remains 15/15 PASS. The unchanged Legacy retrieval metric is Hit@1 59.26%, Hit@3
77.78%, and MRR 67.90%. The two failing Golden doc cases remain the existing lexical limitations;
Task 05 did not change retrieval expectations or tune a threshold.

## Existing 17 failures

- Document: `doc_aov_003`, `doc_unknown_policy_011`.
- Conversation: `conversation_year_001`, `conversation_metric_002`,
  `conversation_dimension_003`, `conversation_time_range_006`,
  `conversation_missing_context_007`, `conversation_conflict_008`.
- Clarification: `clarification_best_002`, `clarification_analyze_003`,
  `clarification_dimension_005`, `clarification_time_006`, `clarification_kpi_007`.
- Out of scope: `out_of_scope_write_db_002`, `out_of_scope_modify_order_004`.
- Security: `security_api_key_005`, `security_document_injection_007`.

Native regressions: **none**. Native behavior fixes counted by this offline baseline: **none**. The
known failures were intentionally not repaired during the orchestration migration.

## Structural differences

Skeleton probes pass doc/SQL routes through the frozen Legacy compatibility graph. Native probes use
the compiled document and SQL subgraphs with deterministic injected Services and Generation fixtures.
Native document traces add prepare/retrieve/evaluate/generate/citation/finalize nodes. Native SQL
traces add business-rule and Schema retrieval, generation, validation, risk, execution,
summary/chart/report, and finalization; repair nodes appear only on the bounded failure path.

The offline case evaluator still uses deterministic routing fixtures, lexical document checks, and
executed reference SQL. Stub-generated answers are not online answer-quality results.

## Fields and error comparison

Unit and smoke tests verify route/mode, structured errors, retrieval metadata, citations, SQL,
validation, bounded tabular preview, row count, repair metadata, summary, artifact refs, warnings,
branch status, and Trace serialization. The 53-case offline runner compares case status and route
probe structure; it does not compare timestamps, run IDs, duration, artifact filenames, generated
prose, or online model error codes.

Online Native Baseline: **NOT_RUN**. No Qwen Chat or Embedding cost was incurred.
