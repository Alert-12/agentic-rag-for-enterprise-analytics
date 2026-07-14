# Task 04 LangGraph Skeleton Parity

## Compared artifacts

- Golden Set: `enterprise_agent_golden_v1`, version `1.0.0`, 53 unchanged cases.
- Legacy baseline: `evals/baselines/legacy_v1`.
- Candidate: `evals/baselines/langgraph_skeleton_v1`.
- Python: 3.13.7.
- LangGraph: 1.2.9.
- External API calls: none.

## Result

| Target | Cases | PASS | FAIL | ERROR | SKIP | NOT_RUN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Legacy | 53 | 36 | 17 | 0 | 0 | 0 |
| LangGraph skeleton | 53 | 36 | 17 | 0 | 0 | 0 |

Per-case status comparison found 0 differences. Existing Legacy retrieval metrics also remained
Document Hit@1 59.26%, Hit@3 77.78%, and MRR 67.90%.

## Interpretation

This is **skeleton parity**, not a claim that document QA and SQL analysis have been reimplemented
as native subgraphs. The candidate runner keeps the Task 03 deterministic/execution checks and adds
an isolated Graph probe for every executed case. The probe validates Graph construction, routing,
branch traversal, serializable output, node trace, and error isolation with stubbed Legacy execution.
It never calls Qwen.

Therefore the result proves that introducing the main Graph shell did not change the established
offline case statuses. It does not measure online LLM routing or final-answer quality, and it cannot
prove Task 05 subgraph parity before those subgraphs exist.

## Reproduction

```bash
.venv/bin/python -m src.evaluation.cli run-baseline \
  --dataset evals/golden/v1 \
  --target langgraph \
  --mode offline \
  --output evals/baselines/langgraph_skeleton_v1
```

The candidate directory is separate from the immutable Legacy baseline. Comparison code lives in
`src/evaluation/parity.py` and checks both case-ID coverage and per-case status.
