# Evaluation Dataset

> Dataset: `enterprise_agent_golden_v1` (`1.0.0`)
>
> Retrieval baseline remains separately named `retrieval_legacy_v1`.

## Purpose

The Golden Set provides one versioned, protocol-neutral source of expected behavior for the Legacy
Agent, future LangGraph Local/MCP adapters, and later prompt/model candidates. It is evaluation data
and a deterministic runner, not an Evaluation Agent.

Ground Truth is derived from SQLService execution, manual knowledge review, existing deterministic
route behavior, and the existing retrieval evaluator. No LLM output determines correct routes, SQL,
numeric results, documents, or safety decisions.

## Directory Structure

```text
evals/
  golden/v1/
    manifest.json
    rag.json
    sql.json
    conversation.json
    clarification.json
    out_of_scope.json
    security.json
  fixtures/
  baselines/legacy_v1/
    summary.json
    cases.json
    report.md
    environment.json
  generated/README.md
src/evaluation/
  models.py
  dataset_loader.py
  dataset_validator.py
  ground_truth.py
  baseline_runner.py
  result_writer.py
  cli.py
```

The existing `src/rag/evaluation.py`, CLI, and 27-case retrieval dataset are retained. The baseline
runner calls that implementation for `retrieval_legacy_v1`; Hit@K and MRR are not reimplemented.

## Schema

- `EvaluationCase`: immutable case identity, category, question, structured conversation, expected
  outcome, tags, execution mode, enabled flag, and annotation source.
- `ConversationTurn`: `user`, `assistant`, or sparingly used `system` content.
- `ExpectedOutcome`: routes, clarification hints, tool expectations, document metadata, reference SQL,
  expected columns/results, tolerance/order policy, future approval fields, refusal rules, and factual
  answer constraints.
- `DatasetManifest`: name/version/schema, case files/counts, source fingerprint, Ground Truth sources,
  and limitations.
- `CaseExecutionResult`: exactly one of `PASS`, `FAIL`, `ERROR`, `SKIP`, `NOT_RUN`, with serializable
  actual result/errors and an explicit fixture flag.
- `EvaluationSummary`: target/version, separate status counts, category counts, timestamps,
  environment, and separately named existing retrieval metrics.

Models use Task 02 standard-library dataclasses and shared JSON conversion. Golden case files cannot
contain a runtime `status` field.

## Version Rules

- Case IDs are stable after a baseline is published. A semantically different case gets a new ID.
- Correcting metadata without changing meaning increments the dataset patch version.
- Changing Ground Truth semantics or source snapshot increments minor/major version as appropriate.
- `manifest.json` count and category counts must match actual files.
- The source fingerprint covers Schema Catalog, semantic-view Parquet files, and knowledge documents.
- The current fingerprint is machine-independent for identical file bytes, but does not represent
  external website freshness or a committed Git snapshot.

## Ground Truth Workflow

Validate structure:

```bash
.venv/bin/python -m src.evaluation.cli validate-dataset
```

Preview SQL changes without writing (default dry-run):

```bash
.venv/bin/python -m src.evaluation.cli refresh-sql-ground-truth
```

After reviewing the unified diff, explicitly write results:

```bash
.venv/bin/python -m src.evaluation.cli refresh-sql-ground-truth --write
```

Only `sql_analysis` cases with `refresh_sql_ground_truth=true` are processed. The tool does not change
reference SQL, does not execute security rejection cases, calls SQLService validation and read-only
execution, writes stable JSON, and refreshes the source fingerprint.

Verify stored results and drift:

```bash
.venv/bin/python -m src.evaluation.cli verify-ground-truth
```

Verification fails on unsafe SQL, execution/column/result mismatch, tolerance/order mismatch, missing
expected documents, unstable JSON, duplicate IDs, or source fingerprint drift.

## Offline and Online Modes

Offline mode never calls Qwen. It evaluates:

- Dataset schema and logical consistency;
- SQL safety, execution, expected columns, and reference results;
- SQL safety rejection cases without executing them;
- lexical document matches using `src.rag.evaluation.hit_matches()`;
- deterministic Legacy fallback routing for route/conversation fixtures;
- the unchanged 27-case Legacy retrieval metrics;
- serializable output and environment metadata.

Run it with:

```bash
.venv/bin/python -m src.evaluation.cli run-baseline --target legacy --mode offline
```

Route and document results are marked `fixture_based=true`: this means deterministic Legacy fallback
or lexical retrieval, not a live LLM success. A mismatch remains `FAIL`; it is not rewritten to make
the baseline look better.

Online mode can call actual Legacy routing, Doc QA, SQL generation, and answer generation:

```bash
.venv/bin/python -m src.evaluation.cli run-baseline --target legacy --mode online
```

It must only be run with explicit authorization because it may incur Qwen cost. Missing configuration
produces `SKIP` with `Qwen API configuration unavailable`; it is never counted as PASS.

## Status Definitions

- `PASS`: the selected target ran and met the machine-checkable expectations.
- `FAIL`: the target ran successfully but differed from Ground Truth.
- `ERROR`: the case could not be evaluated because runner/service execution raised an unexpected error.
- `SKIP`: the case was selected but a declared prerequisite was unavailable or it was disabled.
- `NOT_RUN`: the case execution mode was not selected.

One case error is isolated and does not terminate the suite.

## Baseline Outputs

`evals/baselines/legacy_v1/` contains stable JSON summary, per-case results, Markdown report, and
environment metadata. The environment records Python/platform, dataset/source versions, model names
without keys, prompt configuration label, Git commit when available, dirty flag, execution mode, and
external-API use.

The current repository is dirty, so `git_dirty=true`. This baseline is a reviewed working-tree
snapshot, not a fully reproducible committed release baseline.

## Known Limitations and Future Reuse

- The knowledge base is small and text-only; no page/modality claim is fabricated for PDF/image data.
- Lexical abstention has no calibrated threshold, so unsupported questions may expose false positives.
- Offline deterministic routing is deliberately weaker than actual online LLM routing.
- Online outcomes are model- and prompt-sensitive and may vary between runs.
- Answer facts are recorded for online/future semantic checks but are not presented as offline answer
  quality passes.
- Task 04 should load the same dataclasses for Graph State evaluation. Task 07 adapters should map
  tool traces to required/forbidden tool fields. Task 11–12 may orchestrate these evaluators but must
  not mutate Golden Set, prompts, safety rules, or permissions.
