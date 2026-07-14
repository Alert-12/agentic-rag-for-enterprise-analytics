# Enterprise Analytics Agent Platform Upgrade Status

> 最后更新：2026-07-14
>
> 当前分支：`upgrade/05-langgraph-subgraphs`
>
> 当前任务：Task 05 — 原生文档问答与 SQL 分析 LangGraph 子图（已完成）

## 总体状态

| Task | 名称 | 状态 | 主要证据/下一动作 |
| ---: | --- | --- | --- |
| 00 | 仓库审计与 Baseline | **Complete** | `REPO_AUDIT.md`、`BASELINE.md`；46/46 测试通过；两种检索指标已实测 |
| 01 | AGENTS.md 和升级规范 | **Complete** | 项目级指令、冻结范围和七项 ADR 已建立；只修改文档 |
| 02 | Service 层与结构化 Schema | **Complete** | 四个 Service、dataclass 契约、Legacy adapter；74/74 测试通过 |
| 03 | Golden Set 与评测数据模型 | **Complete** | 53 cases；15 SQL Ground Truth；105/105 tests；offline baseline 已保存 |
| 04 | LangGraph 核心骨架 | **Complete** | 有限主图、JSON State、Trace、Legacy Bridge；125/125 tests；53-case skeleton parity |
| 05 | 文档问答与 SQL 子图 | **Complete** | 两个原生子图、单次 SQL repair、159/159 tests、53-case native parity |
| 06 | Persistence 与 HITL | **Next** | approve/edit/reject 与恢复 |
| 07 | MCP 工具契约 | Pending | 冻结协议，业务逻辑留在 Service |
| 08 | Knowledge MCP | Pending | 可与 Task 09 并行 |
| 09 | Analytics MCP | Pending | 可与 Task 08 并行 |
| 10 | MCP Client 与切换 | Pending | 保留本地调用回退 |
| 11 | 自动评测核心 | Pending | baseline/candidate 对比 |
| 12 | Evaluation Agent | Pending | 只报告，不修改生产配置 |
| 13 | CI 回归门禁 | Pending | 阻止关键安全指标回归 |
| 14 | App、Demo 与文档集成 | Pending | 最终回归与展示 |

## Task 00 完成记录

### 交付物

- `docs/upgrade/REPO_AUDIT.md`
- `docs/upgrade/BASELINE.md`
- `docs/upgrade/STATUS.md`

### 验证结果

- Python 3.13.7，pip 26.0.1。
- `pip check` 通过。
- `unittest`：46 通过、0 失败、0 错误、0 跳过。
- `compileall` 通过。
- Legacy 检索：Hit@1 59.26%，Hit@3 77.78%，MRR 67.90%。
- Embedding + FAISS：Hit@1 88.89%，Hit@3 96.30%，MRR 91.98%；本次调用外部 Qwen Embedding API 实测。
- 数据/DuckDB smoke test：8 raw tables、7 semantic views、15 注册对象，`fact_orders` 99,441 行。
- 没有项目级 formatter、linter、type checker 或 CI 配置可运行。
- 没有修改产品代码或测试。

### 保留风险

- 分支基于 dirty `main`，存在 Task 00 之前的修改、删除和未跟踪文件；提交范围需要单独确认。
- 依赖无锁文件，环境可漂移。
- 结果契约包含 DataFrame 和本地文件路径，不能直接持久化或作为 MCP 输出。
- 模型 client 与全局 settings 缺少依赖注入和统一 trace。
- 当前检索集没有负样本和真实多模态期望。

## Task 01 完成记录

### 交付物

- `AGENTS.md`
- `docs/upgrade/UPGRADE_SPEC.md`
- `docs/upgrade/DECISIONS.md`
- 更新 `docs/upgrade/STATUS.md`

### 范围与验证

- 本任务只修改项目治理和架构规范文档；没有修改产品代码、测试代码或依赖。
- 没有新增或修改产品测试。为确认文档任务未破坏 Python 文件，重新运行现有完整测试：
  46 通过、0 失败、0 错误、0 跳过，`unittest` 报告耗时 0.391 秒。
- `.venv/bin/python -m compileall .` 通过。
- 没有安装 LangGraph、MCP、Formatter、Linter、静态类型检查器或 CI 工具。
- `AGENTS.md` 中的命令全部来自 Task 00 已验证的 `BASELINE.md`。
- `UPGRADE_SPEC.md` 冻结 Goals、Non-goals、目标分层、Hard Constraints、阶段和最终验收。
- `DECISIONS.md` 记录七项 Accepted ADR，并保留 Legacy 路径作为迁移基线。

### 下一任务

执行 Task 02：提取可独立测试的 Service 层并定义可序列化 Schema。不得在 Task 02 之前
开始 LangGraph、HITL、MCP 或 Evaluation Agent 的实现。

## Task 02 完成记录

### 交付物

- `src/services/`：Knowledge、Schema、SQL、Reporting 和 ServiceContainer。
- `src/schemas/`：请求、结果、错误、Tabular 和 artifact 契约。
- `src/adapters/legacy_result_adapter.py`：Internal Result 到 bounded JSON-native result。
- `tests/services/`、`tests/schemas/`、`tests/adapters/`：28 个新增测试。
- `docs/upgrade/SERVICE_ARCHITECTURE.md`；更新 Decisions 和 Repo Audit。

### 范围与验证

- Legacy Agent 保持默认入口；`app.py` 和 `run_agent.py` 无需为 Service 迁移修改。
- 五类路由、Prompt、词法 fallback、SQLGlot、语义层白名单、危险 table function 拒绝、只读
  DuckDB 和最多一次 SQL repair 均保留。
- SQL sandbox 补强为显式拒绝多 statement；SQLService 每次 execute 都重新校验。
- Pydantic 未作为项目直接依赖，故使用标准库 dataclass；没有新增依赖。
- 完整 unittest：74 通过、0 失败、0 错误、0 跳过；原有 46 个与新增 28 个全部通过。
- compileall、pip check、Doc QA 离线 smoke 和 SQL 只读 smoke 通过。
- 未调用外部 Qwen Chat/Embedding；没有 Task 03 Golden Set，未生成 candidate 指标。

### 保留风险

- 路由、SQL 生成/修复、summary 和 report narrative Prompt 仍在 Legacy Agent。
- Internal Result 为 UI 继续保留 DataFrame 和绝对路径；外部调用必须使用 adapter。
- `result_ref` 尚无对象存储实现，本地 URI 只表示 basename 引用。
- 模型 client 和部分底层模块仍依赖 import-time 全局 settings。
- Retriever 仍可能因索引缺失/过期隐式重建；Service 报告 fallback/error，但未改变底层策略。

### 下一任务

只进入 Task 03：建立 Golden Set 与评测数据模型。不要提前实现 LangGraph、MCP 或 Evaluation Agent。

## Task 03 完成记录

### 交付物

- `src/evaluation/`：dataclass 模型、Loader、Validator、Ground Truth、Baseline Runner、Writer、CLI。
- `evals/golden/v1/`：53 个版本化 Golden cases 和 source fingerprint。
- `evals/baselines/legacy_v1/`：离线 summary、cases、report、environment。
- `tests/evaluation/`：31 个离线单元测试。
- `docs/upgrade/EVALUATION_DATASET.md` 和 `GOLDEN_SET_REVIEW.md`。
- ADR-010 至 ADR-013。

### 数据与验证

- 类别：11 doc_qa、15 sql_analysis、8 conversation、7 clarification、5 out_of_scope、7 security。
- 执行模式：19 offline、34 both、0 online-only；53 个全部 enabled。
- 15 条 reference SQL 全部经 SQLService 校验和只读执行生成；一条为空结果。
- Dataset validation、Ground Truth verification 和 refresh dry-run 均通过；dry-run change count 为 0。
- source fingerprint：`sha256:8be718a5736b8fc427856ea6bac83ca525ef0eb3de1ce86ded364e13ab7c7cf3`。
- 完整 unittest：105 passed、0 failed、0 errors、0 skipped（既有 74 + 新增 31）。
- compileall 和 pip check 通过。
- Offline Legacy baseline：36 PASS、17 FAIL、0 ERROR、0 SKIP、0 NOT_RUN。
- SQL 15/15 PASS；失败集中在 deterministic fallback routing 与两个 lexical retrieval cases，
  没有为迎合当前实现而重写 Ground Truth。
- 既有 Legacy retrieval 指标保持 Hit@1 59.26%、Hit@3 77.78%、MRR 67.90%。
- Online baseline 未运行，未产生外部 Qwen 调用或成本。

### 保留风险

- 当前知识库较小且为 Markdown 文本，没有真实 PDF/image page-level Golden cases。
- Offline route/doc 结果明确标记 fixture-based，不代表在线 LLM answer quality。
- 工作区仍为 dirty；environment.json 记录 `git_dirty=true`，不是提交级可复现基线。
- Fingerprint 覆盖本地文件字节，但不覆盖外部网页新鲜度或 checkout 外数据血缘。
- LangGraph、MCP、HITL、CI 和完整 Evaluation Agent 仍未实现。

### 下一任务

只建议进入 Task 04：LangGraph 核心骨架。不要提前实现 MCP、HITL 或 Evaluation Agent。

## Task 04 完成记录

### 交付物

- `src/graph/`：JSON-native State、有限主图、节点、Trace、Legacy Bridge、runner 和独立 CLI。
- `tests/graph/`：17 个 Graph/State/Trace/runtime 测试。
- `tests/evaluation/test_langgraph_baseline.py`：3 个 candidate/parity 测试。
- `evals/baselines/langgraph_skeleton_v1/`：53-case 离线候选结果。
- `docs/upgrade/LANGGRAPH_ARCHITECTURE.md`、`LANGGRAPH_PARITY.md` 和编译 Graph Mermaid。
- ADR-014、ADR-015，以及 Repo Audit/project flow 的真实模块图更新。

### 范围与验证

- LangGraph 1.2.9 已作为直接依赖；Python 3.13.7 环境安装和 `pip check` 通过。
- 主图为无循环 DAG：normalize、route、validate、五路条件边、quality gate、finalize。
- `app.py`、`run_agent.py` 和共享 runtime dispatcher 默认均保留 Legacy；Graph 必须显式启用。
- Graph State、最终结果和 Trace 均可用 `allow_nan=False` JSON 序列化；State 不含 DataFrame、
  client、connection、Retriever、异常对象、二进制或绝对本地路径。
- `doc_qa` 与 `sql_analysis` 通过强制 Legacy runtime 的 Bridge 执行；Bridge 不调用 runtime
  dispatcher，因此不会递归。
- 完整 unittest：125 通过、0 失败、0 错误、0 跳过（既有 105 + 新增 20）。
- compileall、pip check、Golden Set validation 和 15 条 SQL Ground Truth verification 通过。
- 离线 LangGraph skeleton baseline：36 PASS、17 FAIL、0 ERROR、0 SKIP、0 NOT_RUN；与 Legacy
  53 case 的状态差异为 0；未调用 Qwen API。
- Graph CLI 离线 smoke：`general` 路由完成，6 个 Trace 节点，checkpointer 为 `None`。

### 保留风险

- 文档问答和 SQL 分析尚不是原生子图，且 Bridge 内的完整 Legacy workflow 可能再次路由。
- 当前没有 checkpointer、持久化、interrupt、approve/edit/reject 或恢复语义；`thread_id` 仅关联。
- Graph parity 是确定性检查加结构 probe，不代表在线 LLM 路由或最终回答质量。
- Prompt、SQL 生成/修复和 summary/report narrative 仍在 Legacy Agent。
- `app.py` 和 `run_agent.py` 尚未切换到共享 dispatcher，以确保本任务不改变默认产品行为。

### 下一任务

只进入 Task 05：文档问答与 SQL 分析子图。不要提前实现 Task 06 的持久化/HITL，或 MCP、
Evaluation Agent。

## Task 05 完成记录

### 交付物

- `src/graph/subgraphs/`：原生文档问答和 SQL 分析子图，以及共享的安全转换辅助函数。
- `src/services/generation_service.py`：复用既有 Prompt 的可注入生成 facade。
- `src/evaluation/native_probe.py` 与 `langgraph-native` target：确定性原生 Graph 评测入口。
- `tests/graph/subgraphs/`、GenerationService 和 native baseline 测试：34 个新增测试。
- `evals/baselines/langgraph_native_v1/`：独立的 53-case 离线原生候选结果。
- `docs/upgrade/LANGGRAPH_SUBGRAPHS.md`、`LANGGRAPH_NATIVE_PARITY.md`，以及更新后的架构图、
  ADR、Repo Audit 和 project flow。

### 范围与验证

- opt-in 主 Graph 的 `doc_qa` 和 `sql_analysis` 已直接进入原生子图，不调用完整 Legacy Agent、
  runtime dispatcher 或第二次路由；Task 04 Bridge 图只保留为显式 skeleton baseline/debug builder。
- 文档子图只检索一次，保留 FAISS 主路径和词法降级；空结果、检索失败、生成失败分别映射。
- SQL 子图复用 SQLService 的 SQLGlot、单条 SELECT、白名单、危险 table function 和只读 DuckDB
  边界；只有首次执行失败可进入一次修复，修复后必须重校验且不存在第二次修复边。
- Graph State 仅保存 bounded TabularResult 和安全引用；不保存 DataFrame、client、连接、Retriever、
  Exception、traceback、完整 Prompt、绝对路径或秘密。
- 完整 unittest：159 通过、0 失败、0 错误、0 跳过（Task 04 的 125 + 新增 34）。
- compileall、pip check、53-case Golden Set validation 和 15 条 SQL Ground Truth verification 通过。
- Legacy、LangGraph Skeleton、LangGraph Native 离线 baseline 均为 36 PASS、17 FAIL、0 ERROR、
  0 SKIP、0 NOT_RUN；Native 与 Legacy 的逐 case 状态差异为 0。
- 原生 Doc QA smoke：`full_success`，11 个 trace nodes；原生 SQL smoke：`full_success`，16 个
  trace nodes、0 次 repair。所有 smoke 和 baseline 均未调用外部 Qwen API。

### 保留风险

- 默认 `app.py`、`run_agent.py` 和 dispatcher 仍走 Legacy；Graph 必须显式启用。
- Prompt 文案仍位于 Legacy Agent 模块，GenerationService 仅提供复用和依赖注入边界。
- 当前没有 checkpointer、持久化、interrupt、approve/edit/reject 或 resume；SQL 风险字段只记录，
  `hitl_enforced=false`，`thread_id` 仍仅用于关联。
- 图表/报告和叙述基于 bounded preview；没有真正 result storage，Internal Legacy Result 仍为 UI
  保留 DataFrame 和绝对路径。
- 离线 baseline 使用确定性 fixture，不代表在线路由或回答质量；Online Native Baseline 未运行。
- import-time settings 和 Retriever 隐式索引重建尚未完全消除；MCP 和 Evaluation Agent 未实现。

### 下一任务

只建议进入 Task 06：持久化、线程恢复与 Human-in-the-loop。不要提前实现 MCP 或 Evaluation Agent。
