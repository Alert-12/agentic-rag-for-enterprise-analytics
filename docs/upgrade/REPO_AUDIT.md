# Enterprise Analytics Copilot 仓库审计

> 审计日期：2026-07-14
>
> 审计分支：`upgrade/00-repo-baseline`
> 依据：当前工作区源码、测试与实际运行结果。规划文档只用于确认目标，不作为已实现能力的证据。

## 1. 审计结论

当前仓库是一个可运行的单机 Python 原型，已经具备五类路由、多模态 RAG、
Text-to-SQL、SQLGlot 安全检查、只读 DuckDB、一次 SQL 修复、图表、报告和检索评测。
46 个单元测试全部通过，Legacy 与 Embedding + FAISS 的 27 条检索评测均在本次环境中复现。

核心问题不是能力缺失，而是编排、模型调用和结果契约集中在
`src/agents/analytics_agent.py`：该文件有 1,448 行，`run_analysis()` 直接串联路由、
检索、SQL、DataFrame、图表文件和报告文件。当前结构适合演示，但不适合直接加入可持久化
Graph State、HITL 或 MCP 协议层。

当前源码与依赖中没有 LangGraph、MCP、checkpointer、`thread_id` 或 HITL 实现。

## 2. 当前入口

| 入口 | 真实行为 | 状态与副作用 |
| --- | --- | --- |
| `app.py` | Streamlit 多轮聊天入口；调用 `format_conversation_context()` 与 `run_analysis()` | 模块顶层执行 UI；`st.session_state.messages` 保存会话；`@st.cache_resource` 缓存启动结果；启动时写 Parquet、Schema Catalog 和 DuckDB View |
| `run_agent.py` | CLI 单问题入口；准备数据、初始化 DuckDB、执行一次 `run_analysis()` | 无持久会话；每次启动重新准备数据资产 |
| `python -m src.data.prepare_olist_assets` | CSV 转 raw/view Parquet，并生成 Schema Catalog | 写入 `data/processed/` |
| `python -m src.rag.build_doc_index` | 加载知识文件、切块、调用 Embedding、构建 FAISS | 写入 `chunks.json` 与 `doc_chunks.faiss`；需要外部 Embedding API |
| `python -m src.rag.evaluate_retrieval` | 运行 Legacy、Vector 或两者的检索评测 | Legacy 离线；Vector 每个问题调用 Embedding API；可写 JSON 报告 |
| `python -m unittest discover -s tests -v` | 当前完整自动测试入口 | 测试使用 Mock/临时目录，不调用付费模型 |

根目录还存在 `testApi.py` 和未跟踪的 `test.java`，但它们不属于 README 记录的产品或测试入口。

## 3. 实际模块地图

```mermaid
flowchart TD
    UI["app.py / run_agent.py"] --> BOOT["prepare_olist_assets + initialize_duckdb"]
    UI --> ORCH["analytics_agent.run_analysis"]

    ORCH --> ROUTE["safe_classify_question"]
    ROUTE --> CHAT["qwen_client.simple_chat"]
    ROUTE --> RULES["deterministic validation / fallback"]

    ORCH --> DOC["answer_from_docs / search_docs"]
    DOC --> VECTOR["retriever.vector_retrieve"]
    VECTOR --> EMBED["embedding_client + Qwen Embedding API"]
    VECTOR --> FAISS["chunks.json + FAISS"]
    DOC -. "exception fallback" .-> LEGACY["legacy_retriever.naive_retrieve"]
    DOC --> CHAT

    ORCH --> SQLGEN["generate_sql / repair_sql"]
    SQLGEN --> SCHEMA["schema_registry"]
    SQLGEN --> DOC
    SQLGEN --> CHAT
    ORCH --> LINT["sql.sandbox.lint_sql"]
    LINT --> ALLOW["semantic object allowlist"]
    ORCH --> EXEC["sql.sandbox.run_sql"]
    EXEC --> DUCK["read-only DuckDB"]

    ORCH --> SUMMARY["summarize_results"]
    SUMMARY --> CHAT
    ORCH --> CHART["charting.py -> HTML file"]
    ORCH --> REPORT["reporting.py -> Markdown file"]

    EVAL["evaluate_retrieval.py"] --> LEGACY
    EVAL --> VECTOR
    TESTS["tests/test_*.py"] --> ORCH
    TESTS --> LINT
    TESTS --> DOC
    TESTS --> CHART
    TESTS --> REPORT
```

## 4. 能力与真实代码位置

| 能力 | 代码位置 | 已验证行为 |
| --- | --- | --- |
| 五类路由 | `src/agents/analytics_agent.py`: `classify_question`、`validate_route_decision`、`safe_classify_question` | `general`、`doc_qa`、`sql_analysis`、`clarification_needed`、`out_of_scope` |
| 有界路由复核 | 同文件的 `safe_classify_question` | 高置信合法结果直接接受；否则最多一次 verifier；失败走确定性降级；冲突转澄清 |
| 会话上下文 | 同文件的 `format_conversation_context`、`resolve_follow_up_question` | 最近 4 轮、最多 4,000 字符；用于追问路由和 SQL 口径继承 |
| 文档加载 | `src/rag/loaders/`、`document_models.py`、`document_loader.py` | Markdown、PDF、图片及元数据 |
| OCR/视觉增强 | `pdf_renderer.py`、`ocr_client.py`、`vision_client.py`、`image_enrichment.py` | Poppler/pdfium、可选 Tesseract、可选 Qwen-VL、文件缓存和人工复核标记 |
| RAG 切块和向量检索 | `chunker.py`、`retriever.py`、`faiss_store.py`、`embedding_client.py` | 源指纹/配置失效、FAISS、元数据与词法加权 |
| 词法降级 | `legacy_retriever.py`；`analytics_agent.search_docs` | Embedding/FAISS 异常后加载文档并离线检索 |
| Schema 检索 | `src/rag/schema_registry.py` | `run_analysis` 只检索 view layer |
| Text-to-SQL | `analytics_agent.generate_sql` | 文档和 Schema 上下文共同进入模型 Prompt |
| SQL 安全 | `src/sql/sandbox.py` | SQLGlot 解析；单个 `SELECT`；拒绝关键写操作、外部表函数和非白名单对象 |
| 只读执行 | `src/sql/sandbox.py:run_sql`、`duckdb_manager.py:get_connection` | 执行前再次 lint，并用 `read_only=True` 连接 DuckDB |
| SQL 修复 | `analytics_agent.run_analysis`、`repair_sql` | 首次执行异常后只进入一次修复块；修复 SQL 重新 lint 后才执行 |
| 图表 | `src/agents/charting.py` | 模型推荐失败时规则降级；输出 HTML 文件 |
| 报告 | `src/agents/reporting.py`、`analytics_agent.generate_data_report` | 模型报告失败时规则文本降级；输出 Markdown 文件 |
| 检索评测 | `src/rag/evaluation.py`、`evaluate_retrieval.py` | Hit@K、MRR、页码/模态/区块指标和可选 abstention |

## 5. 关键调用链

### 5.1 Web 请求

```text
Streamlit chat_input
  -> format_conversation_context(st.session_state.messages)
  -> run_analysis(question, conversation_context)
  -> result dict
  -> render_result(result)
  -> DataFrame preview + HTML/Markdown file read/download
  -> append result to st.session_state.messages
```

### 5.2 路由

```text
run_analysis
  -> safe_classify_question
     -> classify_question -> simple_chat
     -> deterministic validate_route_decision
     -> [when needed, once] verify_route_decision -> simple_chat
     -> accepted route / deterministic fallback / clarification
```

路由复核是代码结构上的单次分支，不是循环。

### 5.3 文档问答

```text
run_analysis(doc_qa)
  -> answer_from_docs
  -> search_docs
     -> vector_retrieve -> embed_query -> Qwen Embedding API -> FAISS
     -> on exception: load_documents -> naive_retrieve
  -> simple_chat(DOC_QA_SYSTEM_PROMPT)
  -> result dict with doc_hits and summary
```

### 5.4 SQL 分析

```text
run_analysis(sql_analysis)
  -> search_docs + search_schema
  -> generate_sql
     -> search_docs again + render_schema_context + simple_chat
  -> lint_sql (SQLGlot + allowlist)
  -> run_sql
     -> lint_sql again -> read-only DuckDB -> pandas.DataFrame
  -> on first execution failure only:
       repair_sql -> simple_chat
       -> lint_sql(repaired SQL)
       -> run_sql (which lints once more) -> DataFrame
  -> summarize_results -> simple_chat
  -> recommend_chart -> simple_chat or deterministic fallback
  -> create_result_chart -> HTML path
  -> generate_data_report -> simple_chat or deterministic fallback
  -> create_analysis_report -> Markdown path
```

## 6. 状态与持久化现状

| 状态 | 当前存储 | 生命周期/问题 |
| --- | --- | --- |
| 对话消息 | `st.session_state.messages` | 仅 Streamlit 进程/浏览器会话；无 `thread_id`、跨进程恢复或并发控制 |
| 传给模型的会话上下文 | 从消息列表压缩成字符串 | 丢失结构化 turn/state；默认最近 4 轮、4,000 字符 |
| 单次 Agent 结果 | 未版本化的 Python `dict` | 字段多且混合 JSON 值、DataFrame、文件路径；没有 Schema 校验 |
| SQL 结果 | `pandas.DataFrame` 直接放入结果字典 | 不可直接 JSON 序列化，不适合 Graph checkpoint 或 MCP |
| 图表/报告 | `outputs/charts/*.html`、`outputs/reports/*.md` | 结果仅保存本地绝对路径；缺少生命周期、引用 ID 和清理策略 |
| 数据资产 | `data/processed/` 下 Parquet、Schema JSON、DuckDB | 入口启动时隐式重建/注册；本地单进程假设 |
| RAG 索引 | `chunks.json`、`doc_chunks.faiss` | 检索时可能因缺失/过期隐式重建并调用外部 API |
| 视觉缓存 | `data/processed/rag/assets/vision_cache` | 本地文件缓存；无集中索引或清理策略 |
| 配置 | `.env` -> import-time 全局 `settings` | 进程内固定；测试需要 patch 模块属性或环境后重新导入 |

## 7. 外部与系统依赖

- Qwen OpenAI-compatible Chat API：路由、复核、文档回答、SQL 生成/修复、总结、图表推荐、报告。
- Qwen Embedding API：索引构建和每次 Vector query embedding。
- Qwen-VL：可选图像 OCR/描述；`RAG_ENABLE_VISION=false` 时关闭。
- DuckDB：本地分析数据库；查询使用只读连接。
- FAISS/NumPy：本地向量索引和相似度检索。
- Pandas/PyArrow：CSV、DataFrame 和 Parquet 数据资产。
- SQLGlot：DuckDB SQL 解析和安全边界。
- Streamlit：Web UI 和进程内会话状态。
- pdfplumber、pypdfium2、Pillow：PDF/图片入库。
- Poppler `pdftoppm`：当前环境可用；Tesseract 当前环境不可用。

## 8. 阻碍重构的耦合点

### P0：必须在 LangGraph/MCP 前处理

1. **编排与业务能力集中。** `run_analysis()` 同时拥有路由分支、异常映射、重试策略、
   SQL 安全调用、结果转换和输出文件创建。单独测试节点或替换执行器需要 patch
   `analytics_agent` 模块内多个符号。
2. **结果契约不可持久化。** `_base_result()` 返回的普通字典直接包含 DataFrame、嵌套字典、
   本地绝对文件路径和大段上下文。它不能直接成为可靠 Graph State 或 MCP output。
3. **模型依赖通过模块级导入绑定。** 所有生成式能力直接调用导入到
   `analytics_agent` 的 `simple_chat`；没有 client/protocol 注入、请求 ID、统一超时/重试策略、
   模型调用 trace 或成本统计。现有测试可以 patch，但服务组合和集成测试较脆弱。
4. **配置是 import-time 全局单例。** `src/config.py` 在导入时执行 `load_dotenv()` 并创建
   `settings = Settings()`；路径、模型和密钥隐式流入几乎所有模块。
5. **检索具有隐式写操作和外部调用。** `load_doc_index()` 在索引缺失或过期时自动构建，
   使看似只读的搜索可能写磁盘并调用 Embedding API。

### P1：迁移过程中需要兼容

6. **Streamlit 顶层代码和业务启动耦合。** 导入 `app.py` 就执行页面配置和渲染；
   `bootstrap_project()` 同时做 CSV 转换和 DuckDB 注册，难以用普通应用工厂测试。
7. **同一 SQL 路径重复检索。** `run_analysis()` 先获取 doc/schema，随后 `generate_sql()`
   又自行检索 doc/schema，增加延迟和模型上下文不一致风险。
8. **DataFrame 跨越多层。** DuckDB -> Agent -> summary/chart/report -> Streamlit/CLI 均传递
   DataFrame；下游函数依赖 DataFrame 方法和 dtype，不存在可序列化结果引用层。
9. **文件对象由业务流程直接创建。** Chart/Report 函数在默认目录写文件并返回绝对路径；
   UI 随后自行打开文件。没有 artifact store 接口、元数据或访问边界。
10. **错误协议分散。** `ERROR_MESSAGES`、异常捕获、日志和返回字典在
    `analytics_agent.py` 中手工组合；检索错误有时被映射成 `OUT_OF_SCOPE`，不能稳定区分
    外部服务失败、空结果和用户越界。
11. **会话状态是压缩字符串。** 多轮状态由 UI 消息格式反推，后续 checkpoint 恢复、
    审批恢复和评测逐节点对比缺少结构化字段。

### P2：工程与评测风险

12. **依赖没有锁定。** `requirements.txt` 只有下限，当前环境已安装明显高于下限的版本；
    没有 lock file、`pyproject.toml` 或受支持 Python 版本范围。
13. **没有项目级质量门禁。** 没有 Ruff/Black/Mypy/Pyright 配置、pre-commit 或 CI workflow。
14. **现有评测面窄。** 27 条检索案例全部为应命中文本案例，没有 case ID、负样本、
    页码、模态或区块类型期望，因此相关指标和 abstention 当前均为 `null`。
15. **缺少端到端确定性 baseline。** 现有单元测试覆盖关键局部分支，但没有完整路由准确率、
    SQL 结果正确性、最终回答、HITL 或工具调用轨迹评测。

## 9. 必须保持的安全与行为不变量

- 保留五类路由以及确定性校验和词法检索降级。
- 路由复核最多一次；SQL 修复最多一次；不得变为无限循环。
- 所有生成或人工编辑后的 SQL 都必须重新经过同一套 SQLGlot 安全检查。
- 所有 SQL 执行必须使用只读 DuckDB，并只访问语义层白名单对象。
- 保留对外部文件/远程扫描表函数的拒绝。
- 图表或报告失败不能破坏已经得到的业务总结。
- 后续 MCP 只能包装可直接测试的 Python Service，不能复制业务或安全逻辑。
- 后续 Evaluation Agent 只能报告结果和建议，不能自动修改生产 Prompt、安全规则或权限。

## 10. 建议的拆分顺序

下一任务只应创建项目级 Agent 规则和升级规范。随后在 Task 02 中先定义可序列化 Schema，
把知识检索、Schema 检索、SQL 校验/执行和 artifact 生成提取为普通 Python Service；保留
`run_analysis()` 作为兼容适配器。完成 Service 边界和 Golden Set 后，再进入 LangGraph。

## 11. Task 02 后的真实模块变化

Task 02 新增 `src/schemas/`、`src/services/` 和 `src/adapters/`。现有 RAG、Schema Catalog、
SQL sandbox、DuckDB、chart 和 report 实现没有复制或移动；Service 只包装这些模块。

```mermaid
flowchart TD
    UI2["app.py / run_agent.py"] --> LEGACY2["analytics_agent.run_analysis"]
    LEGACY2 --> CONTAINER2["lazy ServiceContainer"]
    CONTAINER2 --> KS["KnowledgeService"]
    CONTAINER2 --> SS["SchemaService"]
    CONTAINER2 --> QS["SQLService"]
    CONTAINER2 --> RS["ReportingService"]
    KS --> EXISTING_RAG["existing vector + lexical retrievers"]
    SS --> EXISTING_SCHEMA["existing schema registry"]
    QS --> EXISTING_SQL["existing SQLGlot sandbox + read-only DuckDB"]
    RS --> EXISTING_OUTPUT["existing charting + reporting"]
    LEGACY2 --> ADAPTER2["to_serializable_result"]
```

## 12. Task 04 后的真实模块变化

Task 04 新增 `src/graph/` 和 LangGraph 1.2.x 运行依赖。默认产品入口仍直接使用 Legacy
Agent；新的 runtime dispatcher 只有在显式选择 `langgraph` 时才构建主图。

```mermaid
flowchart TD
    ENTRY4["existing app.py / run_agent.py"] --> LEGACY4["Legacy run_analysis (default)"]
    OPT4["explicit Graph CLI / runtime flag"] --> GRAPH4["finite LangGraph main DAG"]
    GRAPH4 --> STATIC4["general / clarification / out-of-scope nodes"]
    GRAPH4 --> BRIDGE4["Legacy Bridge"]
    BRIDGE4 --> LEGACY4
    LEGACY4 --> SERVICES4["Task 02 Services"]
    GRAPH4 --> SERIAL4["JSON-native state + bounded trace"]
    EVAL4["Task 03 evaluator"] --> LEGACYBASE4["legacy_v1"]
    EVAL4 --> GRAPHBASE4["langgraph_skeleton_v1"]
```

Document QA and SQL are not native subgraphs yet. No checkpointer, persistence, interrupt, HITL,
MCP, or Evaluation Agent exists. `thread_id` currently provides correlation only.

`analytics_agent.py` 仍拥有编排和 Prompt，但检索、Schema lookup、SQL execution 和 artifact
creator 的依赖选择已委托 Service。Legacy wrapper 保留原函数名和旧结果字段。SQL sandbox 现在
显式验证恰好一条 parsed statement，使原审计中声明的单条 SELECT 成为真实可测试边界。

仍存在的主要耦合是 Prompt/编排、模型 client 与底层全局 settings、检索隐式索引重建，以及
Internal Result 中为 UI 保留的 DataFrame/绝对路径。详见 `SERVICE_ARCHITECTURE.md`。

## 13. Task 05 后的真实模块变化

`src/graph/subgraphs/` 现包含原生 document-QA 与 SQL-analysis 子图。默认 Graph builder 不再把
这两个 route 连到完整 Legacy workflow。`src/services/generation_service.py` 复用原 Prompt 函数，
并允许 Graph 传入已检索的 evidence/Schema，消除二次路由和 Graph 分支内重复检索。

SQL 子图直接调用 SchemaService、SQLService 和 ReportingService；修复路径只有一个显式 repair
节点，修复后完整重校验，第二次执行失败只能结束。State 只保存 TabularResult preview。Task 04
Bridge 图仍仅用于冻结的 skeleton baseline/debug，不是 native runtime 路径。

当前仍没有 checkpointer、Persistence、HITL、MCP 或 Evaluation Agent。风险元数据已生成但不会
暂停执行；`thread_id` 仍只表示关联。
