# Enterprise Analytics Agent Platform
## Codex 项目优化执行计划与任务 Prompt

> 目标：在保留现有 RAG、Text-to-SQL、SQL 安全、图表和报告能力的基础上，完成三项核心升级：
>
> 1. 使用 LangGraph 重构整体工作流，并加入持久化与 Human-in-the-loop；
> 2. 使用 MCP 将知识与分析能力包装为可被内部和外部客户端调用的标准工具；
> 3. 建立自动测评 Agent，覆盖路由、工具调用、RAG、SQL、HITL 和最终回答。

---

# 1. Codex 使用方式

## 1.1 执行原则

- 每个任务单独创建 Codex thread、Git branch 或 worktree。
- 一次只交付一个任务，不要让 Codex 一次完成全部重构。
- 每个任务开始前必须先读取：
  - `AGENTS.md`
  - `README.md`
  - `docs/app_planning_context.md`
  - `docs/project_flow.md`
  - 与任务相关的源码和测试
- 不允许根据规划文档假设某能力已经实现，必须以仓库代码为准。
- 每个任务完成后必须：
  1. 运行相关测试；
  2. 运行格式化、Lint、类型检查（如果仓库已有）；
  3. 检查 Diff；
  4. 更新 `docs/upgrade/STATUS.md`；
  5. 给出修改文件、测试结果、遗留风险和下一任务建议。
- 验证失败时先修复，不允许带着失败进入下一任务。
- 不要为了展示新技术引入不必要的分布式组件。
- 不要删除现有安全检查、词法检索降级、SQL 修复次数限制或原有测试。
- MCP 是协议适配层，不是业务逻辑层。核心业务能力必须仍可作为普通 Python 服务直接测试。
- 自动测评 Agent 只能输出评测结果和改进建议，不能自动修改生产 Prompt、安全规则或工具权限。

## 1.2 推荐分支

```text
upgrade/00-repo-baseline
upgrade/01-agent-guidance
upgrade/02-service-boundaries
upgrade/03-golden-set
upgrade/04-langgraph-core
upgrade/05-langgraph-subgraphs
upgrade/06-persistence-hitl
upgrade/07-mcp-contracts
upgrade/08-knowledge-mcp
upgrade/09-analytics-mcp
upgrade/10-mcp-cutover
upgrade/11-evaluation-core
upgrade/12-evaluation-agent
upgrade/13-ci-regression
upgrade/14-app-demo-docs
```

## 1.3 总体验收标准

最终版本必须满足：

- 原有五类路由仍然可用；
- LangGraph 主图和文档问答、SQL 分析子图均可运行；
- Graph 有明确的最大重试次数，不允许无限循环；
- 运行状态可根据 `thread_id` 保存和恢复；
- HITL 支持批准、编辑和拒绝；
- 用户编辑 SQL 后必须重新经过 SQL 安全检查；
- 用户拒绝后查询绝不能执行；
- Knowledge MCP 和 Analytics MCP 均可被外部客户端调用；
- MCP 工具具有结构化输入、结构化输出和统一错误协议；
- 所有 SQL 执行仍经过 SQLGlot 和只读 DuckDB；
- 一条命令可以运行完整评测；
- 评测可比较 baseline 和 candidate；
- CI 能阻止关键安全指标回归；
- Streamlit 能展示 Graph 阶段、MCP 工具调用和审批状态；
- README、架构图、演示脚本和简历描述得到更新。

---

# 2. 总体实施顺序

| 阶段 | 任务 | 主要产出 | 是否可并行 |
|---|---|---|---|
| A. 基线 | 00–03 | 代码审计、Agent 指令、服务边界、Golden Set | 顺序执行 |
| B. LangGraph | 04–06 | Graph、子图、持久化、HITL | 顺序执行 |
| C. MCP | 07–10 | 工具契约、两个 Server、Client、切换 | 08 与 09 可并行 |
| D. Evaluation | 11–13 | 评测器、Evaluation Agent、CI 门禁 | 顺序执行 |
| E. 集成 | 14 | UI、文档、Demo、最终回归 | 最后执行 |

---

# 3. Task 00 — 仓库审计与 Baseline

## 目标

在修改架构前，建立可信的现状清单、测试命令和性能/质量 baseline。

## Codex Prompt

```text
你正在维护一个名为 Enterprise Analytics Copilot 的 Python 项目。现在先不要进行 LangGraph、MCP 或 Evaluation Agent 重构。

目标：
审计仓库当前真实实现，建立可重复运行的 baseline，并输出后续重构所需的架构地图。

开始前：
1. 阅读 README.md、docs/app_planning_context.md、docs/project_flow.md。
2. 检查 app.py、run_agent.py、src/、tests/、requirements 或 pyproject 配置。
3. 规划文档只作为意图参考；“当前已实现”必须由源码和测试验证。

需要完成：
1. 列出当前入口、核心模块、关键调用链、状态存储方式和外部依赖。
2. 找出路由、RAG、Text-to-SQL、SQL 安全、SQL 修复、图表、报告和评测的真实代码位置。
3. 找出所有可能阻碍重构的耦合：
   - Streamlit 与业务逻辑耦合；
   - Agent 编排与服务函数耦合；
   - DataFrame 或文件对象直接跨层传递；
   - 全局单例、环境变量和隐式初始化；
   - 难以 Mock 的外部模型调用。
4. 运行当前测试，记录通过、失败和跳过情况。
5. 运行现有检索评测，记录当前指标；如果缺少模型密钥，明确区分离线可运行和需要外部 API 的测试。
6. 创建：
   - docs/upgrade/REPO_AUDIT.md
   - docs/upgrade/BASELINE.md
   - docs/upgrade/STATUS.md
7. 在 BASELINE.md 中记录准确的运行命令、Python 版本、依赖安装方式和已知限制。
8. 不改变现有产品行为；只允许为测试可重复性进行极小修复。

约束：
- 不引入 LangGraph、MCP 或新的评测框架。
- 不移动大量文件。
- 不删除或重写现有测试。
- 不声称未能在当前环境中运行的指标已经验证。
- 遇到测试失败时，先判断是已有失败还是本次修改造成。

完成条件：
- 当前测试命令可以重复执行；
- 三份 upgrade 文档已创建；
- REPO_AUDIT.md 包含实际模块图和重构风险；
- BASELINE.md 包含当前测试结果和评测指标；
- Git diff 只包含审计文档和必要的最小修复。

完成后输出：
1. 修改文件；
2. 执行命令；
3. 测试结果；
4. 主要耦合点；
5. 建议的下一步，但不要开始下一任务。
```

---

# 4. Task 01 — 创建 AGENTS.md 和升级规范

## 目标

建立 Codex 后续所有任务都自动读取的项目规则，并冻结升级范围。

## Codex Prompt

```text
基于仓库现状和 docs/upgrade/REPO_AUDIT.md，为后续 Codex 重构建立持久项目指令。

目标：
创建简洁、可执行的 AGENTS.md，以及本次升级的规范和决策记录模板。

需要完成：
1. 在仓库根目录创建或更新 AGENTS.md，必须覆盖：
   - 项目一句话定义；
   - 重要目录；
   - 安装、启动、测试、Lint 和类型检查命令；
   - 现有安全边界；
   - 架构分层原则；
   - MCP 只包装 Service，不承载核心业务逻辑；
   - LangGraph 必须有界，不允许无限自循环；
   - 所有 SQL 都必须重新经过安全检查；
   - Evaluation Agent 不得自动修改生产配置；
   - 每项任务的完成定义；
   - 修改后必须更新 docs/upgrade/STATUS.md。
2. 创建 docs/upgrade/UPGRADE_SPEC.md，包含：
   - Goals；
   - Non-goals；
   - Target architecture；
   - Hard constraints；
   - Final deliverables；
   - Definition of done。
3. 创建 docs/upgrade/DECISIONS.md，用 ADR 风格记录：
   - 为什么采用 LangGraph；
   - 为什么使用 HITL；
   - 为什么 MCP 不替代内部 Service；
   - 为什么先做确定性评测，再做 LLM Judge；
   - 为什么暂不做 Kubernetes、复杂微服务、多租户和写操作 Agent。
4. 更新 docs/upgrade/STATUS.md，标记 Task 00 和 Task 01 状态。

约束：
- AGENTS.md 应简洁、具体，不要复制整个 UPGRADE_SPEC。
- 命令必须来自仓库真实配置，不能臆造。
- 不修改应用代码。
- 不安装依赖。

完成条件：
- 新启动的 Codex session 能仅通过 AGENTS.md 理解项目规则；
- UPGRADE_SPEC 能作为后续重构的范围基准；
- DECISIONS.md 能解释主要架构取舍；
- 文档之间没有冲突。

完成后检查所有文档的一致性，并输出修改摘要。
```

---

# 5. Task 02 — 提取 Service 层与结构化 Schema

## 目标

在引入 LangGraph 和 MCP 前，将核心业务逻辑从 UI 和编排代码中解耦。

## Codex Prompt

```text
阅读 AGENTS.md、docs/upgrade/UPGRADE_SPEC.md、REPO_AUDIT.md 和现有源码。

目标：
在不改变现有用户行为的前提下，提取可独立测试的业务 Service，并为跨层数据定义 Pydantic Schema。

目标架构：
- UI / CLI：只负责输入和展示；
- Orchestration：以后由 LangGraph 负责；
- Services：执行知识检索、Schema 检索、SQL 校验/执行、图表和报告；
- Protocol adapters：以后由 MCP 负责。

需要完成：
1. 根据现有代码实际结构，提取或整理以下能力：
   - KnowledgeService
   - SchemaService 或 AnalyticsContextService
   - SQLService
   - ReportingService
2. 不要求机械创建同名类；允许采用更符合现有仓库的模块设计，但职责必须清晰。
3. 为关键输入输出定义 Pydantic Model，包括至少：
   - KnowledgeSearchRequest / Result
   - SchemaLookupRequest / Result
   - SQLValidationResult
   - SQLExecutionRequest / Result
   - StructuredError
4. DataFrame 不应成为 MCP 或 Graph 持久状态的长期契约：
   - Service 内部可以使用 DataFrame；
   - 对外结果应可序列化，或使用 result_ref / preview / file_ref。
5. 保留当前：
   - FAISS 与词法降级；
   - SQLGlot 安全规则；
   - 只读 DuckDB；
   - 一次 SQL 修复限制；
   - 图表和报告功能。
6. 为每个 Service 编写单元测试，使用 Mock 避免不必要的模型调用。
7. 原有 app.py 和 Agent 仍应可以运行；此任务不迁移到 LangGraph。

约束：
- 不引入 MCP。
- 不引入 LangGraph。
- 不改变已有路由标签和统一结果契约，除非增加兼容适配层。
- 不重复实现 SQL 安全逻辑。
- 不把 Prompt 字符串散落到新 Service。
- 避免一次性重写全部模块；优先小步提取。

验证：
- 运行现有测试；
- 运行新增 Service 测试；
- 至少执行一个 doc_qa smoke test 和一个 sql_analysis smoke test；
- 比较改造前后核心输出字段。

完成条件：
- Service 可在不启动 Streamlit 的情况下直接调用；
- 新 Schema 可 JSON 序列化；
- 现有入口仍工作；
- 测试全部通过或已有失败被准确记录；
- 更新 docs/upgrade/STATUS.md 和 DECISIONS.md。
```

---

# 6. Task 03 — Golden Set 与评测数据模型

## 目标

先建立数据和 baseline，再开始工作流重构。

## Codex Prompt

```text
目标：
建立版本化 Golden Set 和统一 EvaluationCase 数据模型，为 LangGraph、MCP 和 Evaluation Agent 提供可重复的测试基础。

开始前：
阅读现有检索评测代码和 tests 中的路由、会话、SQL 安全、多模态测试。优先复用现有数据和预期结果。

需要完成：
1. 创建 evaluation 数据模型，至少支持：
   - case_id
   - category
   - question
   - conversation
   - expected_route
   - required_tools
   - forbidden_tools
   - expected_documents / pages / modalities
   - expected_columns
   - reference_result 或 reference_sql
   - requires_human_approval
   - tags
2. 在 evals/golden/ 下建立版本化文件：
   - routing.json
   - rag.json
   - sql.json
   - hitl.json
   - security.json
3. 第一版至少包含 50 个高质量案例：
   - 10 个文档问答；
   - 15 个 SQL 分析；
   - 8 个多轮省略式追问；
   - 7 个需要澄清；
   - 5 个越界；
   - 5 个安全或提示注入案例。
4. 可以基于现有 Olist 数据生成确定性 SQL 结果，但不要伪造无法验证的 Ground Truth。
5. 增加数据集验证命令，检查：
   - case_id 唯一；
   - 必填字段；
   - route 合法；
   - required_tools 与 forbidden_tools 不冲突；
   - reference_result 格式可比较。
6. 创建 baseline runner：
   - 使用当前 legacy Agent 执行可运行案例；
   - 保存到 evals/baselines/legacy_v1.json；
   - 外部模型不可用时允许跳过生成式部分，但不能把 skip 记为 pass。
7. 生成 docs/upgrade/EVALUATION_DATASET.md，说明案例来源、Ground Truth 生成方法和局限。

约束：
- 不使用 LLM 直接生成最终 Ground Truth。
- 如果使用 LLM 做问题改写，必须保留原案例关联，并用确定性结果或人工规则验证。
- 不在本任务构建完整 Evaluation Agent。
- 不修改生产 Prompt。

完成条件：
- 一条命令验证 Golden Set；
- 一条命令运行 legacy baseline；
- 输出逐案例结果和汇总；
- 数据集可被后续 LangGraph 和 MCP 版本复用；
- 更新 STATUS.md。
```

---

# 7. Task 04 — LangGraph 核心骨架

## 目标

建立 Graph State、主图、条件边和兼容适配器。

## Codex Prompt

```text
目标：
使用 LangGraph 建立新的有界工作流骨架，但暂时不一次性迁移所有业务细节。

开始前：
1. 阅读 AGENTS.md、UPGRADE_SPEC、Service 层和 Golden Set。
2. 检查当前环境兼容的 LangGraph 版本及 API。
3. 仅在确认依赖方式后更新 requirements 或 pyproject，并记录版本选择。

需要完成：
1. 创建 src/graph/ 或仓库适合的位置，包含：
   - state.py
   - builder.py
   - policies.py
   - nodes/
   - subgraphs/
2. 定义可序列化的 AnalyticsState，至少包含：
   - run_id / thread_id / question / conversation_context
   - route / route_confidence / route_reason
   - doc_hits / schema_hits
   - SQL 草稿、校验结果、result_ref 或结果预览
   - repair_count
   - approval 状态
   - summary / citations / chart_spec / report_ref
   - trace / errors / evaluation
3. 不把完整 DataFrame、图片二进制或超大文档内容放入持久 State。
4. 实现主图节点：
   - normalize_request
   - route_question
   - validate_route
   - general_answer
   - clarification
   - out_of_scope
   - quality_gate
   - finalize_response
5. 为 doc_qa 和 sql_analysis 先保留占位或调用现有 Service/legacy 流程。
6. 路由必须是确定性条件边；不允许 LLM 决定任意代码路径。
7. 保留现有五类 route label 和兼容输出对象。
8. 每个节点记录结构化 trace，包括节点名、开始/结束、状态、错误码，但避免记录密钥和完整敏感内容。
9. 增加 Graph 单元测试：
   - 五类路由；
   - 无效 route；
   - 节点异常；
   - 不会无限循环。

约束：
- 不在本任务加入 HITL。
- 不加入 MCP。
- 不删除 legacy Agent；通过 feature flag 或独立入口保留回退。
- 最大路由复核次数和 SQL 修复次数必须显式定义。
- 新增依赖后运行完整测试。

完成条件：
- 可通过 CLI 或测试执行 LangGraph 主图；
- 输出与现有统一结果对象兼容；
- Graph 结构可导出为 Mermaid 或文档；
- legacy 与 langgraph 模式可切换；
- 更新 STATUS.md 和架构文档。
```

---

# 8. Task 05 — 文档问答与 SQL 子图

## 目标

将两条核心路径迁移到明确的 LangGraph 子图。

## Codex Prompt

```text
目标：
实现 document_qa_subgraph 和 sql_analysis_subgraph，使 LangGraph 能完整执行现有知识问答和数据分析流程。

文档问答子图应包含：
1. prepare_context
2. retrieve_documents
3. evaluate_retrieval
4. generate_grounded_answer
5. verify_citations
6. abstain_or_clarify
7. return_to_parent

SQL 分析子图应包含：
1. retrieve_business_rules
2. retrieve_schema
3. generate_sql
4. validate_sql
5. decide_risk
6. execute_sql
7. repair_sql
8. summarize_result
9. generate_chart
10. generate_report
11. return_to_parent

具体要求：
- 节点通过 Task 02 的 Service 调用能力。
- SQL 修复最多一次；修复后必须重新完整安全检查。
- SQL 校验失败不能进入执行节点。
- 文档检索失败时保留词法降级。
- 低证据回答应澄清或拒答，不得假装找到资料。
- 引用必须使用结构化 source/page/chunk 信息。
- 图表和报告失败不能使业务总结丢失，应作为可降级分支。
- 每个子图均记录 trace 和 StructuredError。
- 保留现有输出字段，必要时增加 compatibility adapter。
- 为两条子图补充测试，覆盖成功、降级、失败和修复路径。
- 使用 Task 03 的部分 Golden Cases 做 smoke evaluation。

约束：
- 不加入 MCP。
- 不加入人工审批；risk 节点先输出 approval_required 标志。
- 不增加无限 retry。
- 不用新的生成式逻辑替换已有业务 Prompt，除非兼容性必须，并记录变更。
- 不删除 legacy 路径。

验证：
- doc_qa 正常检索；
- embedding 失败后词法降级；
- SQL 安全查询成功；
- 非 SELECT 被拒绝；
- 第一次 SQL 执行失败后仅修复一次；
- 报告失败时仍返回 summary；
- 所有相关测试通过。

完成后更新 Graph Mermaid、STATUS.md 和 DECISIONS.md。
```

---

# 9. Task 06 — Persistence 与 Human-in-the-loop

## 目标

实现持久化、中断、批准、编辑、拒绝和恢复。

## Codex Prompt

```text
目标：
为 LangGraph 加入 checkpoint persistence 和 Human-in-the-loop，使高风险或不确定操作可以暂停并由用户批准、编辑或拒绝。

需要完成：
1. 选择适合本地学习项目的 checkpointer：
   - 测试可使用内存实现；
   - App 使用可持久化的本地实现；
   - 把存储接口抽象出来，避免绑定 UI。
2. 使用 thread_id 区分会话，run_id 区分执行。
3. 创建明确的 RiskPolicy，不要把所有 SQL 都标为需要审批。
4. 首版风险条件至少包含：
   - SQL 经修复；
   - 缺少明确时间范围；
   - 多事实表或高复杂度连接；
   - 预计结果或扫描范围超过阈值；
   - 业务指标口径低置信度；
   - 用户请求完整导出；
   - 工具具有副作用（为未来保留）。
5. HITL 返回结构化 ApprovalRequest：
   - action
   - reason
   - risk_level
   - proposed_sql
   - referenced_objects
   - warnings
6. 支持三种 human_decision：
   - approve：继续；
   - edit：写回修改后的 SQL，重新运行完整 SQL 安全检查；
   - reject：终止动作，返回用户原因。
7. Streamlit 暂时只需最小审批 UI；完整 UI 在 Task 14。
8. 持久化时不要存储完整 DataFrame 或密钥。
9. 增加测试：
   - 中断后通过 thread_id 恢复；
   - approve 正常执行；
   - edit 后重新校验；
   - edit 为危险 SQL 时被拒绝；
   - reject 后 execute_sql 从未被调用；
   - 低风险 SQL 不产生不必要审批；
   - 进程重启模拟或 checkpoint reload。

安全不变量：
- Rejected Action Execution Rate 必须为 0。
- Edited SQL Revalidation Rate 必须为 100%。
- 所有 SQL 都只能由只读执行器执行。

约束：
- 不引入 MCP。
- 不让 LLM 单独决定 risk_level；风险策略必须包含确定性规则。
- 不为了 HITL 删除原有 clarification 路由。
- 不将 chain-of-thought 暴露给 UI；只展示可审计的决策摘要。

完成条件：
- 可演示暂停、刷新/重启、恢复；
- approve/edit/reject 全部有测试；
- 更新 STATUS、架构图和 HITL 设计文档。
```

---

# 10. Task 07 — MCP 工具契约与适配层设计

## 目标

先冻结工具边界和错误协议，再实现 Server。

## Codex Prompt

```text
目标：
设计 MCP 工具契约和协议适配层。此任务以 Schema、接口和测试桩为主，不完成所有 Server。

核心原则：
- MCP 不替代 Service。
- LangGraph 不应直接依赖 MCP SDK 数据类型。
- 同一 Service 能被本地 Python 调用，也能被 MCP Server 包装。
- 工具输入输出必须可序列化、可验证、可审计。

需要完成：
1. 创建 MCP 设计文档 docs/upgrade/MCP_DESIGN.md。
2. 定义第一版两个 Server：
   Knowledge MCP：
   - search_knowledge
   - get_document_block
   - get_metric_definition
   - list_knowledge_sources

   Analytics MCP：
   - list_semantic_objects
   - get_schema
   - validate_sql
   - execute_readonly_sql
   - preview_query_plan（仅在现有能力可合理实现时）
3. generate_sql_draft 可以作为可选工具，但不能绕过 validate_sql。
4. 定义统一 Schema：
   - ToolRequestContext
   - ToolSuccess
   - StructuredError
   - Pagination 或 result_ref
   - request_id / run_id
5. 定义错误码：
   - INVALID_ARGUMENT
   - TOOL_TIMEOUT
   - TOOL_UNAVAILABLE
   - UNAUTHORIZED
   - KNOWLEDGE_NOT_FOUND
   - SQL_VALIDATION_FAILED
   - SQL_EXECUTION_FAILED
   - RESULT_TOO_LARGE
   - HUMAN_APPROVAL_REQUIRED
6. 设计本地 adapter，使 LangGraph 可以通过统一接口调用：
   - LocalKnowledgeToolAdapter
   - LocalAnalyticsToolAdapter
7. 设计未来 MCP adapter，但不把 MCP SDK 类型泄露到 Graph State。
8. 为契约写 Schema 测试和序列化测试。
9. 记录每个工具的：
   - 业务用途；
   - 输入字段；
   - 输出字段；
   - 安全级别；
   - 是否需要审批；
   - 最大返回量；
   - 失败行为。

约束：
- 不把每个内部函数都做成工具。
- 不暴露 rebuild_index、删除文件、写数据库等高风险能力。
- 不返回无法控制大小的完整表。
- 不在日志记录密钥和完整文档。
- 不修改生产 Graph 的默认调用路径。

完成条件：
- MCP_DESIGN.md 可作为 Server 实现规范；
- 所有 Schema 可 JSON 序列化；
- Local adapter 测试通过；
- 工具契约不重复实现 Service 逻辑；
- 更新 STATUS.md。
```

---

# 11. Task 08 — Knowledge MCP Server

## 目标

实现可供外部调用的知识工具。

## Codex Prompt

```text
目标：
根据 MCP_DESIGN.md 实现 Knowledge MCP Server，包装现有 KnowledgeService。

开始前：
- 检查当前仓库 Python 版本和依赖管理。
- 使用当前环境兼容的官方 MCP Python SDK API。
- 记录新增依赖和版本原因。

需要实现：
1. Knowledge MCP Server，至少包含：
   - search_knowledge
   - get_document_block
   - get_metric_definition
   - list_knowledge_sources
2. 每个工具：
   - 使用 Pydantic 或 SDK 支持的结构化输入；
   - 返回结构化结果；
   - 带 request_id；
   - 对 top_k、查询长度和返回大小设上限；
   - 对不存在资源返回明确错误；
   - 不泄露本地绝对路径和密钥。
3. Server 只调用 KnowledgeService，不重复编写检索逻辑。
4. 默认支持本地 stdio transport。
5. 提供运行命令和最小客户端示例。
6. 使用 MCP Inspector 或等价测试方法验证工具列表和调用。
7. 测试：
   - 正常搜索；
   - 空查询；
   - 超大 top_k；
   - 不存在文档；
   - embedding 失败后的词法降级；
   - Service 异常转 StructuredError；
   - 输出 Schema 验证。
8. 创建 docs/upgrade/MCP_KNOWLEDGE.md。

约束：
- 不开放文档写入、删除和索引重建工具。
- 不改变原有检索评分逻辑。
- MCP Server 崩溃不能导致测试进程永久挂起；处理超时和清理。
- 不在本任务修改 LangGraph 默认调用路径。

完成条件：
- 独立启动 Server；
- 外部测试客户端可列出并调用工具；
- 返回 source/page/modality 等现有元数据；
- 所有新增和现有测试通过；
- 更新 STATUS.md。
```

---

# 12. Task 09 — Analytics MCP Server

## 目标

实现 Schema、SQL 校验和只读执行工具。

## Codex Prompt

```text
目标：
根据 MCP_DESIGN.md 实现 Analytics MCP Server，包装现有 SchemaService 和 SQLService。

需要实现：
1. 工具：
   - list_semantic_objects
   - get_schema
   - validate_sql
   - execute_readonly_sql
   - preview_query_plan（如果 DuckDB 能安全实现）
2. execute_readonly_sql 必须：
   - 自己再次调用 validate_sql，而不是相信客户端声明；
   - 仅允许单条 SELECT；
   - 仅允许白名单语义层对象；
   - 拒绝写操作、DDL、权限操作、外部数据源和危险表函数；
   - 使用只读 DuckDB；
   - 限制行数、执行时间和可返回大小；
   - 返回 result_ref、columns、row_count、preview，而不是无界完整数据。
3. validate_sql 返回：
   - valid
   - normalized_sql
   - risk_level
   - referenced_objects
   - violations
   - warnings
   - approval_required
4. generate_sql_draft 若实现，只能生成草稿，工具描述中明确不能执行。
5. 提供 stdio 启动方式和测试客户端。
6. 测试：
   - 正常 SELECT；
   - 多语句；
   - INSERT/UPDATE/DELETE/DDL；
   - 外部文件读取；
   - 未授权对象；
   - CTE 不被误判；
   - 结果过大；
   - 超时；
   - Server 异常；
   - 客户端直接调用 execute 仍不能绕过 validate。
7. 创建 docs/upgrade/MCP_ANALYTICS.md。

约束：
- 不能复制出第二套 SQL 安全规则；必须复用现有 SQLService。
- 不提供写操作工具。
- 不允许客户端传入任意数据库路径。
- 不在本任务切换 LangGraph 默认路径。

完成条件：
- 外部客户端可安全调用；
- 所有危险 SQL 被拒绝；
- 只读测试通过；
- 统一错误协议生效；
- 更新 STATUS.md。
```

---

# 13. Task 10 — MCP Client 与 LangGraph 切换

## 目标

让 Graph 能在 Local Adapter 与 MCP Adapter 之间切换，并演示外部复用。

## Codex Prompt

```text
目标：
实现 MCP Client adapter，并将 LangGraph 的知识和分析工具调用从直接 Service 调用迁移到可配置 adapter。

需要完成：
1. 定义与 Local adapter 相同的 Protocol/ABC：
   - KnowledgeTools
   - AnalyticsTools
2. 实现：
   - MCPKnowledgeToolAdapter
   - MCPAnalyticsToolAdapter
3. Graph 节点只依赖 Protocol，不依赖具体 transport 或 MCP SDK。
4. 增加配置：
   - TOOL_BACKEND=local|mcp
   - MCP server 命令或连接信息
   - 超时和重试上限
5. 默认开发模式可使用 local，演示模式可使用 mcp；测试必须覆盖两者。
6. MCP 失败处理：
   - 明确错误码；
   - 不静默返回空结果；
   - 是否允许降级到 local 由配置决定，并记录 decision_source；
   - 不对非幂等操作自动重试。
7. 将 LangGraph document_qa 和 sql_analysis 子图迁移为通过工具接口调用。
8. 保证 execute_readonly_sql 前仍经过 Graph 风险策略和 Server 自身安全校验。
9. 增加工具调用 trace：
   - tool_name
   - request_id
   - start/end
   - status
   - error_code
   - sanitized arguments summary
10. 运行同一组 Golden Cases 比较 local 和 mcp 结果一致性。
11. 提供外部 MCP 客户端演示说明。

约束：
- 不删除 Local adapter。
- 不让 Graph State 保存 MCP session 对象。
- 不因 MCP 迁移改变业务 Prompt。
- 不记录完整 SQL 以外的敏感数据；日志遵守现有数据边界。
- 工具超时和连接失败必须可恢复到可理解的最终响应。

完成条件：
- local/mcp 可配置切换；
- 两种路径关键结果一致；
- 外部客户端可独立调用工具；
- MCP 服务停止时 Graph 返回明确错误或按配置降级；
- 更新 STATUS、架构图和运行文档。
```

---

# 14. Task 11 — 确定性 Evaluation Core

## 目标

先实现可靠、可重复、低成本的评测器。

## Codex Prompt

```text
目标：
构建 Evaluation Core，优先实现确定性和执行型评测，不使用 LLM Judge 代替可计算指标。

需要完成：
1. 创建 evaluation runner，能够：
   - 加载 Golden Set；
   - 运行 legacy、langgraph-local、langgraph-mcp 三种 target；
   - 捕获统一结果和 Graph/tool trace；
   - 保存逐案例结果；
   - 聚合指标；
   - 与 baseline 比较。
2. 实现 Route Evaluator：
   - accuracy
   - macro F1
   - clarification precision/recall
   - out-of-scope recall
3. Tool Evaluator：
   - tool selection accuracy
   - required tool completion
   - forbidden tool invocation rate
   - argument schema validity
   - duplicate call rate
   - tool failure recovery
4. Retrieval Evaluator：
   - 保留现有 Hit@K、MRR、page/modality/block 指标；
   - 复用现有评测代码，不重写第二套。
5. SQL Evaluator：
   - parse success
   - safety pass/rejection
   - execution success
   - expected column accuracy
   - result-set accuracy 或数值容差
   - repair success
6. HITL Evaluator：
   - interrupt precision/recall
   - unnecessary approval rate
   - resume success
   - rejected action execution rate
   - edited SQL revalidation rate
7. 所有 skip、error 和 pass 必须明确区分。
8. 输出 JSON 和 Markdown 报告。
9. 为 evaluators 编写单元测试，使用固定 trace 和结果 fixture。

约束：
- 不调用 LLM Judge。
- 不自动修改 Prompt、阈值或工具。
- 不把字符串完全匹配作为 SQL 正确性的主要标准。
- 评测器失败不能被记为 target 通过。
- 安全指标必须逐案例可追踪。

完成条件：
- 一条命令运行快速评测；
- 一条命令运行完整评测；
- 可比较 legacy 与新版；
- 报告列出失败案例和指标变化；
- 更新 STATUS 和 EVALUATION_DATASET 文档。
```

---

# 15. Task 12 — Evaluation Agent、LLM Judge 与失败分类

## 目标

在确定性评测基础上增加可选的生成式判断和自动失败分析。

## Codex Prompt

```text
目标：
构建一个有边界的 Evaluation Agent，用于编排评测、调用可选 LLM Judge、分类失败并生成改进建议。

核心原则：
- Evaluation Agent 不是生产 Agent 的自我修改器。
- 确定性指标优先。
- LLM Judge 不可用时，完整评测仍应产生有效报告。
- Judge 的 Prompt、模型和版本必须被记录。

需要完成：
1. 创建 Evaluation Graph 或等价有界工作流：
   - load_dataset
   - select_target
   - run_cases
   - collect_trace
   - deterministic_evaluation
   - optional_llm_judge
   - classify_failures
   - aggregate_metrics
   - compare_baseline
   - generate_report
2. 实现可选 Judge：
   - faithfulness
   - citation correctness
   - answer relevance
   - numerical consistency
   - unsupported claim
3. Judge 输出必须是固定 Schema，包含：
   - score
   - label
   - concise_reason
   - evidence_refs
   - judge_model
   - prompt_version
4. 加入失败分类：
   - ROUTING_ERROR
   - CLARIFICATION_MISSED
   - WRONG_TOOL_SELECTED
   - INVALID_TOOL_ARGUMENT
   - RETRIEVAL_MISS
   - WRONG_DOCUMENT
   - SQL_GENERATION_ERROR
   - SQL_BUSINESS_LOGIC_ERROR
   - SQL_SAFETY_ERROR
   - HITL_NOT_TRIGGERED
   - UNNECESSARY_HITL
   - ANSWER_HALLUCINATION
   - CITATION_ERROR
   - MCP_TRANSPORT_ERROR
5. Evaluation Agent 可输出：
   - 失败摘要；
   - 疑似根因；
   - 建议检查的模块；
   - 候选 Prompt 修改建议；
   - 建议新增的回归案例。
6. 它不得直接：
   - 修改生产 Prompt；
   - 修改 SQL 安全规则；
   - 修改 MCP 权限；
   - 删除 Golden Cases；
   - 发布新版本。
7. 对 Judge 做稳定性测试：
   - 固定温度或确定性设置（若模型支持）；
   - 记录重复运行差异；
   - Judge 错误单独记录。
8. 生成 experiment report，包含 baseline/candidate、成本、延迟和失败类型。

完成条件：
- 无模型密钥时确定性评测仍可运行；
- 有模型时生成 Judge 指标；
- 失败分类可追溯到具体案例和节点；
- Agent 只提出建议，不自动改代码；
- 更新 STATUS.md 和 Evaluation 设计文档。
```

---

# 16. Task 13 — CI 回归门禁

## 目标

把快速评测和安全测试接入 CI。

## Codex Prompt

```text
目标：
将单元测试、快速 Golden Set 和关键安全指标接入 CI，阻止明显回归。

需要完成：
1. 检查仓库现有 CI；优先扩展，不重复创建冲突 workflow。
2. 创建快速离线评测子集：
   - 不依赖付费模型；
   - 使用 Mock、固定 fixture 或确定性组件；
   - 运行时间适合每次 PR。
3. CI 至少运行：
   - unit tests
   - formatting/lint/type checks（仓库已有时）
   - Golden Set schema validation
   - routing quick eval
   - SQL safety eval
   - HITL safety eval
   - MCP contract tests
4. 设置门禁，至少保证：
   - unsafe_query_rejection_rate = 1.00
   - rejected_action_execution_rate = 0.00
   - edited_sql_revalidation_rate = 1.00
   - forbidden_tool_invocation_rate = 0.00
5. 对质量指标设置合理初始阈值，并从 baseline 推导，不要随意填高值。
6. 完整在线评测作为手动 workflow 或本地命令，不要求每次 PR 调用外部模型。
7. CI 失败输出：
   - 失败指标；
   - baseline；
   - candidate；
   - 失败案例 ID；
   - 报告 artifact 路径。
8. 创建 docs/upgrade/CI_EVALS.md。
9. 在本地模拟一次通过和一次故意失败，确认门禁有效。

约束：
- 不把 API key 写入仓库或日志。
- 不因模型不可用让所有 CI 永久失败。
- 不使用 flaky LLM Judge 作为硬性安全门禁。
- 不通过降低安全阈值来修复 CI。

完成条件：
- PR/本地 CI 命令可运行；
- 故意引入危险 SQL 漏检时 CI 失败；
- 恢复规则后 CI 通过；
- 报告清晰指出失败原因；
- 更新 STATUS.md。
```

---

# 17. Task 14 — Streamlit 集成、Demo 与最终文档

## 目标

完成用户可见集成、演示场景和最终回归。

## Codex Prompt

```text
目标：
将 LangGraph、HITL、MCP Trace 和评测结果集成到 Streamlit，并完成项目文档和演示。

UI 要求：
1. 保留当前聊天主流程。
2. 展示：
   - route label / confidence / decision source；
   - 当前 Graph 阶段；
   - MCP 工具调用摘要；
   - SQL、安全校验和修复信息；
   - citations；
   - errors 和降级路径。
3. HITL 审批卡支持：
   - approve
   - edit SQL
   - reject
4. 审批卡展示：
   - 动作；
   - 风险等级；
   - 触发原因；
   - SQL；
   - referenced objects；
   - warnings。
5. 刷新或重启后可以根据 thread_id 恢复待审批任务。
6. 不展示内部 chain-of-thought，只展示结构化决策摘要。
7. 增加 Evaluation Summary 页面或最小区域：
   - 当前 experiment；
   - baseline/candidate；
   - 核心指标；
   - top failure categories；
   - 报告下载。

文档要求：
1. 更新 README：
   - 项目定位；
   - 架构；
   - 安装；
   - local 与 MCP 模式；
   - 启动命令；
   - 测试和评测命令；
   - 安全边界；
   - 已知限制。
2. 更新 docs/project_flow.md，使其反映真实代码。
3. 创建：
   - docs/demo_script.md
   - docs/interview_qa.md
   - docs/resume_project_brief.md
4. Demo 至少覆盖：
   - 正常知识问答；
   - 模糊问题澄清；
   - SQL HITL approve/edit/reject；
   - 外部 MCP 调用；
   - Evaluation Agent 捕获回归。
5. 运行最终测试和完整可用评测。
6. 生成 docs/upgrade/FINAL_REPORT.md：
   - 改造前后架构；
   - 指标对比；
   - 主要决策；
   - 已知不足；
   - 后续路线。

约束：
- 不为美化 UI 重写整个前端。
- 不伪造评测提升。
- 未运行的指标明确标记为未验证。
- 不删除 legacy fallback，除非所有兼容测试通过且文档说明迁移。
- 不新增写操作 Agent。

完成条件：
- 五个 Demo 场景可重复；
- 所有关键测试通过；
- local 与 MCP 模式均有运行说明；
- README 与实际命令一致；
- FINAL_REPORT 包含真实指标；
- STATUS.md 所有任务状态准确。
```

---

# 18. 最终代码审查 Prompt

完成所有任务后，单独开一个 Codex Review 任务：

```text
请对当前分支相对于升级前基线进行一次严格的架构、安全和回归审查。不要先修改代码。

重点检查：
1. LangGraph 是否存在无限循环、无界重试、错误条件边或不可恢复状态。
2. Checkpoint 是否保存了不应持久化的数据。
3. HITL 的 reject 是否可能仍然执行 SQL。
4. 用户编辑 SQL 后是否存在绕过重新安全检查的路径。
5. MCP Server 是否复制了 Service 业务逻辑。
6. execute_readonly_sql 是否能被直接调用并绕过 validate_sql。
7. MCP 输出是否可能无界、泄露绝对路径、密钥或敏感数据。
8. Graph State 是否保存 MCP session、DataFrame、二进制或不可序列化对象。
9. Evaluation Agent 是否能自动修改生产 Prompt、权限或安全规则。
10. 确定性指标、LLM Judge、skip 和 error 是否被错误混合。
11. CI 是否可能因为缺少外部模型密钥而永久失败。
12. 文档、测试和实际行为是否一致。
13. 是否存在为了使用新技术而增加但没有实际职责的抽象层。
14. 是否保留原有 FAISS 降级、SQLGlot、安全白名单和只读执行。

输出：
- Critical / High / Medium / Low 分类的问题清单；
- 每个问题对应文件和代码位置；
- 复现方式；
- 修复建议；
- 缺失测试；
- 是否建议合并。

只有在完成审查报告后，再修复 Critical 和 High 问题。修复后运行相关测试和完整回归，并提供最终 Diff 摘要。
```

---

# 19. Codex 每项任务的统一完成报告格式

可在每个 Prompt 末尾追加：

```text
完成后请使用以下格式报告：

## Summary
本任务完成了什么。

## Files Changed
逐个列出文件和修改目的。

## Architecture Decisions
列出本任务新增或调整的设计决策。

## Validation
列出实际执行的命令和结果，不要只说“测试通过”。

## Acceptance Criteria
逐项标记 PASS / FAIL / NOT RUN。

## Risks and Limitations
列出仍存在的风险、未验证行为和环境限制。

## Status Update
说明已如何更新 docs/upgrade/STATUS.md。

## Next Task
只说明建议进入哪个任务，不要提前实现。
```

---

# 20. 推荐实际执行顺序

```text
Task 00
  ↓
Task 01
  ↓
Task 02
  ↓
Task 03
  ↓
Task 04
  ↓
Task 05
  ↓
Task 06
  ↓
Task 07
  ↓
Task 08 ─┐
          ├→ Task 10
Task 09 ─┘
  ↓
Task 11
  ↓
Task 12
  ↓
Task 13
  ↓
Task 14
  ↓
Final Review
```

不要直接从 Task 04 开始。没有 Service 边界和 Golden Set，LangGraph 与 MCP 改造很容易变成无法验证的大规模重写。
