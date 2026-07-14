# Service Architecture

> 状态：Task 02 已实现。范围仅包含协议无关的 Python Service、结构化契约和 Legacy 兼容层；
> 不包含 LangGraph、MCP 或 Evaluation Agent。

## 1. 分层

```mermaid
flowchart TD
    UI["Streamlit / CLI"] --> LEGACY["Legacy Agent Compatibility Layer"]
    LEGACY --> CONTAINER["ServiceContainer"]
    CONTAINER --> KNOWLEDGE["KnowledgeService"]
    CONTAINER --> SCHEMA["SchemaService"]
    CONTAINER --> SQL["SQLService"]
    CONTAINER --> REPORTING["ReportingService"]
    KNOWLEDGE --> RAG["Existing FAISS + lexical retrieval"]
    SCHEMA --> CATALOG["Existing schema catalog"]
    SQL --> SANDBOX["Existing SQLGlot sandbox + read-only DuckDB"]
    REPORTING --> ARTIFACTS["Existing chart/report modules"]
    LEGACY --> SERIALIZER["Legacy result adapter"]
    SERIALIZER --> EXTERNAL["Bounded JSON-native result"]
```

`app.py` 和 `run_agent.py` 仍调用 `analytics_agent.run_analysis()`。Legacy Agent 保留五类路由、
Prompt、一次 route verifier、一次 SQL repair 和当前结果字段；检索、Schema、SQL 以及
chart/report 文件创建入口改为委托 Service。

## 2. 结构化契约

契约位于 `src/schemas/`，使用标准库 `dataclass`。仓库没有直接声明 Pydantic，因此本任务没有
为可由 dataclass 完成的契约增加隐式依赖。所有契约提供 `to_dict()` 和 `to_json()`：

- `StructuredError`：只保存错误码、公开消息、retryable、stage 和 JSON-native details，不保存
  Exception 或 traceback。
- `KnowledgeSearchRequest`、`KnowledgeHit`、`KnowledgeSearchResult`：区分安全 `source_ref` 与仅供
  Legacy 使用、不参与序列化的内部 payload。
- `SchemaLookupRequest`、`SchemaColumn`、`SchemaObject`、`SchemaLookupResult`：保留语义对象、字段、
  类型、描述、业务规则、来源和分数。
- `SQLValidationResult`、`SQLExecutionRequest`、`SQLExecutionResult`：分离校验、执行、错误和数据。
- `TabularResult`：用 columns、bounded rows、row_count、truncated、result_ref 和 preview_limit
  替代公开 DataFrame。
- `ReportingResult`、`ArtifactReference`：分离安全引用与内部绝对路径。

序列化会处理 Timestamp、date/time、Decimal、NumPy scalar、NaN/NaT、Path、集合及超长字符串。
Decimal 以字符串保留精度；NaN/NaT 转为 `null`；日期时间使用 ISO 8601。

## 3. Service 职责

### KnowledgeService

- 主路径委托现有 Embedding + FAISS Retriever；异常后委托现有 loader 和 lexical Retriever。
- 空命中是成功空列表；两条检索路径异常不会伪装成空成功。
- fallback 成功设置 `fallback_used=true`，并保留结构化 primary error。
- query/top_k 在调用 Retriever 前验证；公开命中不含本机绝对路径。

### SchemaService

- 委托 `schema_registry.search_schema()`，限定 view layer；不生成 SQL、不依赖 UI。
- 空 catalog 与 Retriever 异常分别表示成功空结果和结构化失败。

### SQLService

- `validate_sql()` 委托唯一的 `src/sql/sandbox.py` SQLGlot 规则。
- `execute_readonly_sql()` 每次执行都自行重新校验，不接受绕过参数。
- 默认 executor 仍是 `sandbox.run_sql()`，它再次 lint 并调用 `get_connection(read_only=True)`。
- `sandbox.lint_sql()` 显式要求恰好一条 parsed statement，落实单条 SELECT 不变量。
- Service 不修改 SQL、不 repair、不循环。`timeout_seconds` 当前只作为保留字段；传入时明确
  warning，不伪造 timeout 能力。

### ReportingService

- 委托现有 HTML chart 和 Markdown report creator。
- chart/report 失败返回结构化 warning/error，并保留 summary 与 TabularResult。
- 对外只提供 `local-chart://name` / `local-report://name`，内部 UI 仍可获得真实路径。

### ServiceContainer

`build_services(settings_obj, **overrides)` 是统一组合入口。默认依赖在函数调用时导入，不在模块
import 时连接数据库、重建索引或调用模型。Legacy Agent 用 `get_services()` 延迟构建并缓存。
测试可注入完整 Service 或单独替换 retriever、validator、executor、chart/report creator。
没有引入依赖注入框架。

## 4. Internal 与 Serializable Result

Internal Result 为兼容 UI 可以包含 DataFrame、绝对 artifact path、原始 doc path 和调试上下文。
`to_serializable_result()` 创建独立外部视图：DataFrame 转 bounded `TabularResult`，路径字段转
`local://filename`，非 JSON scalar 被规范化，大字符串被截断，并且原 Internal Result 不变。

`local://`、`local-chart://` 和 `local-report://` 只表示当前单机可识别的 basename 引用，不代表
对象存储或远程下载服务。`result_ref` 当前为 `null`，没有伪造远程存储能力。

## 5. Legacy 兼容层

`analytics_agent` 保留 `search_docs()`、`search_schema()`、`lint_sql()`、`run_sql()`、
`create_result_chart()` 和 `create_analysis_report()` 等现有调用/测试 patch 点。它们委托 Service，
再转换回 Legacy dict/DataFrame/path。因此 `app.py`、`run_agent.py` 无需修改，`results_df`、
`doc_hits`、`schema_hits`、`lint_result`、`chart`、`report`、`summary` 和错误码仍存在；新调用方可
显式使用 Service 契约或 adapter。

## 6. 有意保留在 Legacy Agent 的逻辑

- 路由 Prompt、route validation/verifier、Doc QA 回答 Prompt；
- SQL 生成/repair Prompt、summary、chart recommendation 和 report narrative Prompt；
- 程序式编排、Legacy error code 映射、一次 SQL repair、conversation context 压缩。

`generate_sql()` 和 `repair_sql()` 为 Prompt 渲染仍直接调用 registry。Task 04–05 图节点化时应复用
SchemaService 返回值，消除重复检索；本任务没有全面重写 `analytics_agent.py`。

## 7. 后续接口

Task 04 的 Graph State 只保存 Schema 的 `to_dict()`，不保存 DataFrame、连接、Service 或绝对路径。
节点通过 ServiceContainer 调用知识检索、Schema lookup、SQL validate/execute 和 reporting；repair
counter 留在 Graph State，SQLService 保持无循环。

Task 07 的 Knowledge MCP 应包装 `KnowledgeService.search()`；Analytics MCP 应分别包装 Schema
lookup、SQL validate/execute 和受控 reporting。Handler 只做协议校验、授权和错误映射，不复制
RAG 或 SQL 安全逻辑，且只能输出结构化公开结果。

## 8. 已知限制

- 没有真实 result/artifact storage；本地引用没有跨主机生命周期。
- Legacy Agent、模型 client 和部分底层模块仍使用 import-time 全局 settings；上层已可注入，但
  历史依赖没有完全移除。
- Retriever 仍可能因索引缺失/过期隐式重建并调用外部 API。
- summary 尚未提取，因为它与 Legacy Prompt、会话上下文高度耦合。
- Internal Result 为 UI 继续保留 DataFrame。
- 尚无 Task 03 Golden Set；未安装或实现 LangGraph、MCP、HITL、Evaluation Agent。
