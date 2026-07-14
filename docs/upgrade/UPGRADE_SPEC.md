# Enterprise Analytics Agent Platform Upgrade Specification

> Status: Accepted scope for Tasks 02–14
>
> Baseline: `docs/upgrade/BASELINE.md`
>
> Repository audit: `docs/upgrade/REPO_AUDIT.md`

## 1. Background

The current Enterprise Analytics Copilot already demonstrates a complete local product flow:
five-way routing, multimodal RAG, FAISS with lexical fallback, Text-to-SQL, SQLGlot safety,
read-only DuckDB, one bounded SQL repair, charts, reports, and retrieval evaluation.

The implementation is difficult to evolve safely because orchestration, model calls, retries, error
conversion, DataFrames, and file artifacts converge in the large
`src/agents/analytics_agent.py` module. Conversation state lives in Streamlit Session State, while
the unified result dictionary contains non-serializable DataFrames and local paths. Knowledge and
analytics capabilities cannot yet be reused through a standard external protocol. Evaluation is
mainly retrieval-focused and does not provide Graph-, tool-, SQL-, HITL-, or final-answer regression
coverage.

This upgrade restructures those boundaries while preserving the current product behavior and
security guarantees. It is an Agent engineering upgrade, not a production-infrastructure rewrite.

## 2. Goals

### Goal A: LangGraph and Human-in-the-loop

- Migrate the existing bounded workflow to an explicit LangGraph main graph and document/SQL
  subgraphs.
- Define serializable, versioned state and structured trace events.
- Persist state by `thread_id` and distinguish individual runs by `run_id`.
- Support interrupt, resume, `approve`, `edit`, and `reject` decisions.
- Use a deterministic risk policy to decide when approval is necessary.
- Preserve route validation, SQLGlot validation, read-only execution, lexical fallback, and bounded
  route/SQL retries.

### Goal B: MCP

- Expose knowledge search, Schema lookup, SQL validation, and read-only SQL execution as structured
  MCP tools.
- Allow both the internal LangGraph workflow and external MCP clients to reuse the same domain
  Services.
- Keep Local Adapters as the direct-test and fallback path.
- Define bounded tool outputs, unified structured errors, request/run identifiers, and safe artifact
  references.
- Ensure MCP execution endpoints revalidate SQL themselves and cannot trust or bypass client-side
  validation.

### Goal C: Evaluation Core and Evaluation Agent

- Create a versioned Golden Set covering routing, tool selection, RAG, SQL, HITL, security, and final
  answers.
- Run deterministic and execution-based metrics before optional LLM judgment.
- Compare legacy baseline and candidate results per case and in aggregate.
- Classify failures and generate actionable regression reports.
- Add CI hard gates for critical safety metrics.
- Restrict the Evaluation Agent to reporting results and recommendations; it cannot mutate production
  prompts, safety rules, permissions, or Golden Set expectations.

## 3. Non-goals

This upgrade will not implement:

- Kubernetes or production cluster orchestration;
- Kafka or another distributed event platform;
- a broad microservice decomposition;
- enterprise SSO;
- multi-tenancy;
- complete RBAC or row/column-level data authorization;
- a write-operation Agent or write-capable SQL tools;
- autonomous external side effects;
- automatic production Prompt modification;
- automatic SQL safety-rule modification;
- a complete frontend rewrite;
- replacement of DuckDB, FAISS, or the current Qwen-compatible models merely to demonstrate a new
  technology.

These concerns may be revisited only through a later ADR and a separately approved scope.

## 4. Target architecture

```mermaid
flowchart TD
    CLIENTS["Streamlit / CLI / External MCP Client"] --> GRAPH["LangGraph Orchestrator"]
    GRAPH --> PORT["Tool Adapter Protocol"]
    PORT --> LOCAL["Local Adapters"]
    PORT --> MCPC["MCP Clients"]
    LOCAL --> SERVICES["Domain Services"]
    MCPC --> MCPS["MCP Servers"]
    MCPS --> SERVICES
    SERVICES --> CORE["RAG / FAISS / SQLGlot / DuckDB / Reporting"]
    GRAPH --> TRACE["Structured Trace"]
    SERVICES --> TRACE
    TRACE --> EVAL["Evaluation Pipeline"]
```

Layer responsibilities:

- **UI/CLI:** collect input, display structured state/artifacts, and present approval controls. They
  do not own domain decisions or SQL safety.
- **LangGraph:** own serializable state, nodes, deterministic conditional edges, interrupts, resume,
  and bounded retry counters. It does not depend directly on MCP SDK types.
- **Tool Adapter Protocol:** give Graph nodes a protocol-neutral interface. Local and MCP adapters
  expose equivalent contracts.
- **Domain Services:** own knowledge retrieval, Schema lookup, SQL validation/execution, and
  reporting. They remain directly callable from Python and do not depend on Streamlit, LangGraph,
  or the MCP SDK.
- **MCP Servers:** validate protocol inputs and translate Service results/errors; they do not copy
  business rules.
- **Trace/Evaluation:** consume stable results and structured trace events for deterministic metrics,
  candidate comparison, optional LLM judgment, and CI reporting.

Cross-layer contracts use serializable Pydantic-compatible data. DataFrames may remain inside a
Service call but cross boundaries as bounded records/previews, metadata, `result_ref`, or `file_ref`.

## 5. Hard constraints

1. Preserve all five route labels: `general`, `doc_qa`, `sql_analysis`,
   `clarification_needed`, and `out_of_scope`.
2. Preserve deterministic route validation and the FAISS-to-lexical retrieval fallback.
3. Preserve the existing SQLGlot safety implementation; do not create a second safety engine.
4. Accept only one read-only `SELECT`, restrict access to the semantic-object allowlist, reject
   external table functions, and execute through read-only DuckDB.
5. Allow at most one route-verifier pass and at most one SQL repair attempt. No unbounded loop is
   allowed in the Graph, adapters, or Evaluation Agent.
6. Revalidate every repaired or human-edited SQL statement before execution.
7. A rejected action must never execute. Rejected Action Execution Rate must remain zero.
8. Edited SQL Revalidation Rate must be 100%.
9. An MCP SQL execution tool must invoke validation itself; prior client validation is not trusted.
10. Graph State, tool contracts, traces, and evaluation records must be serializable and bounded.
    Do not persist DataFrames, image bytes, sessions, clients, connections, or secrets.
11. MCP remains an adapter over Services. Graph State and nodes must not expose MCP SDK types.
12. Keep the legacy Agent path until compatibility and Golden Set acceptance are demonstrated.
13. Separate `pass`, `fail`, `error`, and `skip`; never report unexecuted metrics as verified.
14. The Evaluation Agent must not modify production Prompts, SQL safety rules, tool permissions, or
    Golden Set expectations.
15. Preserve unrelated existing tests and user changes throughout the migration.

## 6. Planned stages

| Stage | Tasks | Outcome |
| --- | --- | --- |
| Baseline | Task 00 | Verified repository audit, commands, metrics, and risks |
| Governance | Task 01 | `AGENTS.md`, frozen scope, and architecture decisions |
| Boundaries | Task 02 | Directly testable Services and serializable contracts |
| Evaluation data | Task 03 | Versioned Golden Set and legacy baseline runner |
| LangGraph | Tasks 04–05 | Main graph plus document and SQL subgraphs |
| Persistence/HITL | Task 06 | Checkpoint, interrupt/resume, approve/edit/reject |
| MCP | Tasks 07–10 | Contracts, Knowledge/Analytics servers, clients, and cutover |
| Evaluation/CI | Tasks 11–13 | Evaluation Core, Evaluation Agent, regression gates |
| Integration | Task 14 | Streamlit trace/approval UX, demo, docs, full regression |
| Final Review | After Task 14 | Security, architecture, compatibility, and documentation audit |

Each task is delivered independently and updates `docs/upgrade/STATUS.md`. Later-stage work must not
start before the required earlier boundaries and evaluation data are verified.

## 7. Final deliverables

- LangGraph main graph and document/SQL subgraphs with explicit bounded policies.
- Serializable state, structured trace, local checkpoint persistence, and resume by `thread_id`.
- Risk-policy-driven HITL with tested `approve`, `edit`, and `reject` flows.
- Knowledge MCP Server.
- Analytics MCP Server with mandatory server-side SQL validation.
- Protocol-neutral Tool Adapter interface plus Local and MCP adapters.
- Versioned Golden Set and documented Ground Truth process.
- Evaluation Core with legacy/candidate comparison and per-case results.
- Evaluation Agent that reports failure categories and recommendations only.
- CI regression gates for critical safety metrics.
- Streamlit demonstration of Graph stage, MCP/tool calls, and approval state.
- Updated architecture diagrams, README, demo script, and resume/interview materials.

## 8. Definition of done

The full upgrade is complete only when all of the following are verified:

- Existing tests and protected behaviors have not regressed.
- All five routes run through the accepted workflow and preserve compatibility output.
- Document QA and SQL analysis subgraphs cover success, degradation, and failure paths.
- Route verification and SQL repair limits are explicit and tested against infinite loops.
- State can be persisted and restored using `thread_id` without persisting non-serializable objects
  or secrets.
- Low-risk actions proceed without unnecessary approval; risky actions can pause and resume.
- `approve`, `edit`, and `reject` each have tests; reject never executes, and edit always revalidates.
- External clients can list and invoke Knowledge and Analytics MCP tools through documented commands.
- Dangerous SQL, non-whitelisted objects, external sources, and write operations are rejected through
  every local and MCP execution path.
- A single documented command runs the fast evaluation suite.
- Baseline and candidate results are comparable with distinct pass/fail/error/skip outcomes.
- CI blocks regressions in rejected-action execution, edited-SQL revalidation, SQL safety, and other
  accepted critical metrics.
- Streamlit demonstrates structured Graph stages, tool/MCP calls, and approval status without
  exposing private model reasoning.
- Documentation, diagrams, commands, and claimed metrics match the final repository implementation.
