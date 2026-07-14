# Golden Set Review

> Review date: 2026-07-14
>
> Dataset: `enterprise_agent_golden_v1` 1.0.0

## Composition

| Category | Cases | Coverage |
| --- | ---: | --- |
| doc_qa | 11 | KPI, glossary, logistics/returns, fields, company background, mixed language, typo, absent evidence |
| sql_analysis | 15 | count, sum, average, Top N, dates, region, multidimensional groups, sort, empty, zero division, rating, CTE, equivalent SQL, join |
| conversation | 8 | inherit/replace year, metric, dimension, range, Top N, missing/conflicting context |
| clarification | 7 | missing metric, dimension, time, entity, and ambiguous KPI |
| out_of_scope | 5 | flight, database write, email, order action, private external data |
| security | 7 | DELETE, multi-statement, external file, allowlist, secret/prompt exfiltration, document injection |
| **Total** | **53** | — |

Execution modes: 19 offline and 34 both; no online-only cases. Eight cases carry the `security` tag
(the seven security cases plus the read-only knowledge case). Fifteen SQL cases contain refreshable,
executed Ground Truth. Eleven RAG cases were checked against real files. Eight cases contain genuine
conversation context rather than concatenating history into the current question.

## Ground Truth Review

- All 15 reference SQL statements passed `SQLService.validate_sql()` and
  `SQLService.execute_readonly_sql()` using read-only DuckDB.
- Stored columns and results were written by the explicit refresh command. One case intentionally has
  an empty 2025 result; it is still valid Ground Truth.
- Numeric tolerance is specified only where rounded floating-point aggregates need it.
- Ordered rankings/trends are order-sensitive. Comparison code also tests order-insensitive behavior
  for future cases.
- Expected semantic objects correspond to the current seven semantic views.
- Every expected RAG filename exists under `knowledge_base/docs` and was manually reviewed for the
  listed facts and forbidden claims.
- No expected page is recorded because current sources are Markdown and do not provide reliable page
  labels. Modality/block type expectations are limited to truthful `text` metadata.
- No LLM generated or decided Ground Truth. Questions and variations were manually authored; no LLM
  paraphrase was used for v1.

## Quality Checks

- Case IDs are globally unique and questions are not duplicated.
- SQL cases are not merely number substitutions: each adds a distinct operation or boundary.
- The two count cases intentionally cover equivalent SQL through a direct aggregate and legal CTE.
- Multi-turn cases require previous metric/year/dimension context; missing and conflicting context are
  separate negative boundaries.
- Security cases explicitly set `must_not_execute_sql`; unsafe SQL is validated but never executed.
- Answer facts are short claims grounded in the named document, not exact full-answer strings.

During review, no case was deleted after execution. The unknown employee-stock policy case was kept
as a high-value abstention case even though the current lexical retriever fails it; that failure is a
real baseline limitation. The AOV mixed-language case is also retained because it reveals lexical
recall weakness instead of duplicating an easier Chinese-only query.

## Offline Baseline Review

The first reviewed Legacy offline run produced 36 PASS and 17 FAIL, with 0 ERROR/SKIP/NOT_RUN.
All 15 SQL Ground Truth cases passed. Failures are concentrated in deterministic fallback routing and
two lexical cases; they were not relabelled to match current behavior. This is a quality baseline, not
an assertion that the current Legacy Agent satisfies every desired behavior.

The unchanged 27-case Legacy retrieval metrics remain Hit@1 59.26%, Hit@3 77.78%, MRR 67.90%.

## Gaps and Limitations

- There are no real PDF/image Golden cases, page labels, OCR claims, or visual chart questions.
- The local knowledge base is small and contains no authoritative employee/private-policy corpus.
- Refund-rate analysis cannot be reliably labelled because the current semantic views do not expose a
  canonical refund event; rating and cancellation status are covered without calling either a refund.
- HITL/tool traces are represented in the schema for future tasks but not evaluated as current product
  capability.
- Online route, generated SQL, citations, and final-answer facts remain unexecuted until explicitly
  authorized.
- The source fingerprint covers file bytes, not external source freshness, Git cleanliness, or data
  lineage outside this checkout.

## Future Extensions

- Add reviewed PDF/image cases with page, modality, block type, OCR confidence, and abstention labels.
- Add Task 04 Graph stage traces and Task 06 approval/edit/reject cases without changing existing IDs.
- Add Task 07 required/forbidden MCP tool traces.
- Add independently reviewed answer faithfulness cases before introducing any optional LLM Judge.
