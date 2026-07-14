# Enterprise Analytics Agent Platform Decisions

This document uses a compact Architecture Decision Record (ADR) format. A decision is changed only
by adding a superseding ADR; historical decisions remain readable.

## ADR-001: Use LangGraph as the orchestration layer

**Status:** Accepted

**Context:** The current workflow already contains recognizable stages and deterministic branches,
but `run_analysis()` owns them procedurally. Persistence, interrupts, resume, structured state, and
traceability are required without turning the application into an open-ended autonomous Agent.

**Decision:** Use LangGraph for state, nodes, conditional edges, interruption, checkpoint resume, and
explicit retry counters. Preserve a bounded workflow: route verification and SQL repair remain
limited, and no unconstrained Agent loop is allowed. Domain work remains in Services.

**Alternatives considered:** Keep extending the procedural function; build a custom state machine;
use an open-ended planner/executor loop.

**Consequences:** The workflow becomes inspectable and resumable, but state and node contracts must
be explicit and serializable. LangGraph becomes an orchestration dependency, not a domain layer.

## ADR-002: Trigger Human-in-the-loop through a risk policy

**Status:** Accepted

**Context:** Approval is needed for risky or uncertain operations, but approving every read-only SQL
query would add friction and weaken the demonstration of practical automation.

**Decision:** Use deterministic risk signals to decide when to interrupt. Support `approve`, `edit`,
and `reject`. A rejection terminates the action without execution. An edited SQL statement returns to
the complete SQL safety validation path before any execution. The UI exposes structured reasons and
warnings, never private model reasoning.

**Alternatives considered:** Approve every query; never require approval; let an LLM alone assign
risk and decide whether execution continues.

**Consequences:** Low-risk requests remain fast while risky requests are auditable. Risk-policy
coverage and false-positive/false-negative behavior require deterministic tests.

## ADR-003: MCP does not replace internal Services

**Status:** Accepted

**Context:** Knowledge and analytics capabilities must be callable locally and by external clients.
Putting business logic directly in MCP handlers would couple the application to protocol types and
create duplicate safety paths.

**Decision:** Domain Services are the source of truth. MCP servers validate protocol inputs and wrap
the same Services used by Local Adapters. LangGraph depends on a protocol-neutral Tool Adapter
interface, not MCP SDK types. Keep Local Adapters for direct tests and fallback.

**Alternatives considered:** Put all tool logic in MCP servers; make LangGraph call internal Python
functions directly with no adapter boundary; make MCP the only execution path.

**Consequences:** Local and remote calls share behavior and security rules. Adapter contracts add
some structure but prevent protocol concerns from leaking into Services or Graph State.

## ADR-004: Run deterministic evaluation before LLM-as-a-Judge

**Status:** Accepted

**Context:** Route labels, required/forbidden tools, SQL validity, execution results, and HITL safety
can be checked deterministically. Faithfulness, citation quality, and relevance may require semantic
judgment, but an external Judge is variable and can be unavailable.

**Decision:** Compute deterministic and execution-based metrics first. Use an LLM Judge only for
dimensions such as faithfulness, citation quality, and relevance that are not adequately captured by
deterministic checks. The Judge is never the sole safety gate, and evaluation must still run when the
Judge is unavailable.

**Alternatives considered:** Judge every case with an LLM; use only exact-match metrics; rely on
manual review without a repeatable runner.

**Consequences:** Safety gates remain reproducible and low-cost. Semantic quality still benefits from
optional judgment, but Judge model/version and skips must be recorded separately.

## ADR-005: Defer production-scale infrastructure

**Status:** Accepted

**Context:** The repository is a learning and resume project whose next value is a complete Agent
engineering loop: Services, Graph, HITL, MCP, evaluation, and CI. Production-scale infrastructure
would increase delivery and operating complexity without validating that loop.

**Decision:** Do not introduce Kubernetes, Kafka, broad microservices, multi-tenancy, enterprise
SSO, or write-capable tools in this upgrade. Retain the local DuckDB, FAISS, file artifacts, and
current model integration unless a concrete task proves a compatibility need.

**Alternatives considered:** Split every capability into a service; add a queue/event bus now; build
multi-tenant authorization before the Agent workflow is validated.

**Consequences:** The project stays locally runnable and focused. Production scaling, tenancy, and
enterprise identity remain explicit future work rather than implied capabilities.

## ADR-006: Require serializable Graph State and tool contracts

**Status:** Accepted

**Context:** The current result dictionary contains DataFrames, absolute local paths, and large
context values. Checkpoint persistence and MCP transport require stable, bounded serialization.

**Decision:** Define versioned, Pydantic-compatible cross-layer contracts. DataFrames may remain
inside Services, but boundaries use columns, bounded records/previews, counts, `result_ref`, or
`file_ref`. Do not store image bytes, MCP sessions, API clients, database connections, or other
non-serializable objects in Graph State or tool results.

**Alternatives considered:** Serialize full DataFrames into state; persist arbitrary Python objects;
keep untyped dictionaries and let each adapter convert them independently.

**Consequences:** Persistence, MCP, and evaluation become reliable and testable. Result/artifact
storage needs explicit references and lifecycle rules, and compatibility adapters are required for
the existing UI result dictionary.

## ADR-007: Preserve the Legacy path during migration

**Status:** Accepted

**Context:** LangGraph and MCP will change orchestration and transport boundaries. The current Agent,
46-test suite, and retrieval metrics are the only verified comparison baseline.

**Decision:** Keep the Legacy Agent callable while the new Services, Graph, and MCP paths are built.
The Golden Set and evaluation runner compare Legacy baseline and candidate behavior. Do not remove
the Legacy path until compatibility and acceptance metrics are met; final removal requires a later
decision based on evidence.

**Alternatives considered:** Replace the Legacy path in one cutover; duplicate tests without a shared
baseline; keep both paths indefinitely without an exit criterion.

**Consequences:** Migration and rollback are safer, and regressions are measurable. Temporary adapter
and feature-flag complexity is accepted until candidate acceptance is complete.

## ADR-008: Use standard-library dataclasses for Task 02 contracts

**Status:** Accepted

**Context:** Task 02 needs typed, JSON-serializable contracts. Pydantic exists only as an indirect
environment package and is not declared by this repository. The current boundary validation is small.

**Decision:** Use standard-library dataclasses with shared `to_dict()` / `to_json()` conversion for
initial Service contracts. Keep JSON shapes compatible with a later Pydantic implementation. Exclude
internal payload, path, and DataFrame fields with explicit field metadata.

**Alternatives considered:** Add Pydantic directly; use untyped dictionaries; depend on the indirect
Pydantic installation.

**Consequences:** No dependency is added and Python 3.13 compatibility is retained. Validation lives
at Service boundaries. Task 07 may supersede this if generated JSON Schema provides concrete value.

## ADR-009: Preserve Internal Results and add a serializable view

**Status:** Accepted

**Context:** Streamlit and existing tests consume DataFrames and absolute artifact paths, while future
Graph and MCP boundaries cannot safely persist or transport them.

**Decision:** Keep the Legacy result dictionary as an Internal Result during migration. Add typed
Service results and `to_serializable_result()`. Safe external references expose only local schemes and
basenames; private paths and raw Legacy payloads are excluded. A local reference is not object storage.

**Alternatives considered:** Migrate the UI immediately; embed full DataFrames and artifact contents;
remove Legacy fields now.

**Consequences:** Existing UI behavior remains stable and future boundaries gain bounded JSON. Two
intentional result views coexist until result storage and the Legacy retirement criteria are defined.

## ADR-010: Version the Golden Set with dataclass contracts

**Status:** Accepted

**Context:** Legacy, future LangGraph adapters, and later prompt/model candidates need the same stable
case identities and machine-checkable expectations.

**Decision:** Store `enterprise_agent_golden_v1` as versioned JSON validated through standard-library
dataclass models. Case IDs are globally unique and cannot be reused for different semantics. Keep the
existing 27-case retrieval dataset separately named `retrieval_legacy_v1`.

**Consequences:** Targets can compare against one contract without changing old retrieval metrics.
Schema and dataset version changes must be explicit, and manifest counts/fingerprints are validated.

## ADR-011: Separate offline and online evaluation

**Status:** Accepted

**Context:** SQL, safety, saved expectations, lexical retrieval, and deterministic route fixtures can
run without model access. Actual routing and generation require variable, potentially costly APIs.

**Decision:** Offline evaluation must never call Qwen. Online execution is a separate explicit mode;
missing API configuration produces SKIP, not PASS. Fixture-based results are labelled as such.

**Consequences:** Core regression checks are deterministic and inexpensive. Offline route/document
results must not be described as live LLM answer quality, while online results record model settings.

## ADR-012: Generate SQL Ground Truth through SQLService

**Status:** Accepted

**Context:** Hand-copied values drift and can bypass the same safety boundary used by the product.

**Decision:** Refresh only explicitly marked SQL cases through `SQLService.validate_sql()` and
`execute_readonly_sql()`. Default to dry-run, require `--write`, show a unified diff, never rewrite
reference SQL, and never execute security rejection cases.

**Consequences:** Stored results are tied to a source fingerprint and actual read-only execution.
Source changes intentionally fail verification until reviewed Ground Truth is refreshed.

## ADR-013: Keep five baseline execution statuses distinct

**Status:** Accepted

**Context:** A wrong answer, runner exception, missing model prerequisite, and unselected mode have
different operational meanings and must not collapse into one boolean.

**Decision:** Every case result is exactly PASS, FAIL, ERROR, SKIP, or NOT_RUN. A case exception is
isolated as ERROR and does not terminate the suite. Summaries retain separate category/status counts.

**Consequences:** Reports expose real coverage and operational gaps. Consumers must handle five states
rather than calculating success from a single `ok` flag.

## ADR-014: Introduce LangGraph behind an opt-in runtime boundary

**Status:** Accepted

**Context:** Task 04 must prove the orchestration shell without replacing the verified Streamlit,
CLI, or Legacy Agent behavior before route-specific subgraphs exist.

**Decision:** Keep `app.py`, `run_agent.py`, and the shared dispatcher on the Legacy runtime by
default. Make LangGraph an explicit opt-in through `runtime="langgraph"`, `AGENT_RUNTIME`, or the
Graph-only developer CLI. The Legacy Bridge calls `run_analysis()` directly with a forced Legacy
runtime and never calls the dispatcher.

**Consequences:** Rollback and comparison remain simple, and bridge recursion is structurally
prevented. Document and SQL Graph branches temporarily retain Legacy orchestration until Task 05.

## ADR-015: Keep the Task 04 graph finite and checkpoint-free

**Status:** Accepted

**Context:** Persistence, interrupts, and HITL require lifecycle decisions scheduled for Task 06.
Adding a provisional checkpointer now would blur tested claims and create migration work.

**Decision:** Compile Task 04 as a finite DAG with deterministic conditional edges and no
checkpointer, interrupt, or autonomous loop. Store only JSON-native state and bounded trace. Treat
`thread_id` as correlation metadata until Task 06 provides actual save/resume behavior.

**Consequences:** The graph is inspectable and testable now without claiming persistence. Task 05 can
add bounded route subgraphs; Task 06 must explicitly choose and test the persistence/HITL lifecycle.

## ADR-019: Migrate document QA and SQL analysis to native subgraphs

**Status:** Accepted

**Decision:** The opt-in main Graph directly embeds compiled document-QA and SQL-analysis subgraphs.
Neither branch may call the complete Legacy Agent, runtime dispatcher, or route selector. Retain the
Task 04 Bridge graph only as an explicitly named compatibility baseline/debug builder.

**Consequences:** Each branch has inspectable stages and injectable dependencies without changing the
Legacy product default. Task 06 can add lifecycle edges without re-extracting the workflows.

## ADR-020: Share Prompt implementations through GenerationService

**Status:** Accepted

**Decision:** Keep Prompt strings in the existing generation functions and place an injectable thin
GenerationService above them. Add optional pre-retrieved evidence/Schema and chat-client inputs; do
not copy or modify Prompt text. Legacy callers retain defaults, while native nodes avoid re-retrieval.

**Consequences:** Legacy and Graph use one Prompt source. The facade performs no routing, SQL
validation/execution, retry loop, or artifact creation.

## ADR-021: Model SQL repair as one explicit Graph branch

**Status:** Accepted

**Decision:** Only an initial execution failure can enter one repair node. Increment the State counter
before repair generation, revalidate repaired SQL through SQLService, execute once, and expose no
edge back to repair.

**Consequences:** `sql_repair_count <= 1` is visible in State and topology. Validation failures remain
blocking and cannot be repaired into a safety bypass.

## ADR-022: Store only TabularResult preview in Graph State

**Status:** Accepted

**Decision:** Discard SQLService's internal DataFrame at the execution-node boundary. Store bounded
columns/rows/count/truncation metadata. Existing generation/reporting functions may receive a
node-local DataFrame reconstructed from that preview, never State.

**Consequences:** State remains checkpoint-ready and JSON-native. Graph artifacts and narratives are
based on the bounded preview until a real result store exists.

## ADR-023: Preserve Legacy, Skeleton, and Native baselines separately

**Status:** Accepted

**Decision:** Keep `legacy_v1` and `langgraph_skeleton_v1` unchanged. Publish native results under
`langgraph_native_v1` and expose a distinct `langgraph-native` evaluation target.

**Consequences:** Orchestration migration remains auditable without overwriting historical evidence.
