# Enterprise Analytics Copilot 流程图

> 文档用途：向 LLM、产品、设计和开发人员快速解释项目现状，作为后续 App 规划和头脑风暴的共同上下文。
>
> 状态基线：2026-07-14。默认产品流程仍是 Legacy；第 8 节记录显式启用的 Task 05 原生 Graph。

## 1. 系统全景

```mermaid
flowchart LR
    U["用户"] --> UI["Streamlit App / CLI"]
    UI --> BOOT["启动准备<br/>生成数据资产 + 初始化 DuckDB"]
    UI --> AGENT["Analytics Agent"]

    subgraph ROUTING["问题理解与路由"]
        AGENT --> MEMORY["最近会话上下文"]
        MEMORY --> PRIMARY["LLM 主路由器"]
        PRIMARY --> VALIDATE["确定性规则校验"]
        VALIDATE --> VERIFY["必要时一次独立复核"]
        VERIFY --> DECISION["最终路由决策"]
    end

    DECISION --> GENERAL["general<br/>本地通用回答"]
    DECISION --> DOCQA["doc_qa<br/>知识库问答"]
    DECISION --> SQL["sql_analysis<br/>数据分析"]
    DECISION --> CLARIFY["clarification_needed<br/>追问用户"]
    DECISION --> OOS["out_of_scope<br/>拒绝越界请求"]

    DOCQA --> RAG["FAISS 向量检索<br/>失败时降级到本地词法检索"]
    RAG --> KB[("多模态知识库")]
    RAG --> ANSWER["基于检索上下文生成回答"]

    SQL --> DOCCTX["检索业务规则"]
    SQL --> SCHEMA["检索语义视图 Schema"]
    DOCCTX --> SQLGEN["生成 DuckDB SELECT"]
    SCHEMA --> SQLGEN
    SQLGEN --> SANDBOX["SQLGlot 安全检查"]
    SANDBOX --> DUCK[("只读 DuckDB")]
    DUCK --> SUMMARY["业务总结"]
    DUCK --> CHART["图表推荐与 HTML 图表"]
    DUCK --> REPORT["Markdown 分析报告"]

    GENERAL --> RESULT["统一结果对象"]
    ANSWER --> RESULT
    SUMMARY --> RESULT
    CHART --> RESULT
    REPORT --> RESULT
    CLARIFY --> RESULT
    OOS --> RESULT
    RESULT --> UI
```

## 2. 单次问题处理流程

```mermaid
flowchart TD
    START["收到用户问题"] --> CONTEXT["提取最近 4 轮会话<br/>最多 4000 字符"]
    CONTEXT --> PRIMARY["主路由器返回固定 JSON<br/>label + confidence + intent_analysis"]
    PRIMARY --> VALIDATE{"标签、置信度和<br/>确定性规则是否合法？"}

    VALIDATE -->|"合法且 confidence >= 0.80"| ACCEPT["接受主路由"]
    VALIDATE -->|"低置信度或规则冲突"| ONEVERIFY["仅执行一次独立复核"]
    PRIMARY -. "异常或 JSON 无效" .-> FALLBACK["确定性关键词/上下文兜底"]
    ONEVERIFY -. "复核异常" .-> FALLBACK
    ONEVERIFY --> VCHECK{"复核结果可靠？"}
    VCHECK -->|"与主路由一致"| ACCEPT2["接受复核路由"]
    VCHECK -->|"纠正规则无效的主路由"| ACCEPT2
    VCHECK -->|"仍冲突或不可靠"| CLARIFY["返回澄清问题"]

    ACCEPT --> ROUTE{"最终路由"}
    ACCEPT2 --> ROUTE
    FALLBACK --> ROUTE

    ROUTE -->|"general"| LOCAL["本地固定能力说明"]
    ROUTE -->|"doc_qa"| DOC["进入知识问答"]
    ROUTE -->|"sql_analysis"| ANALYTICS["进入分析工作流"]
    ROUTE -->|"clarification_needed"| CLARIFY
    ROUTE -->|"out_of_scope"| REJECT["返回范围说明"]

    LOCAL --> OUTPUT["统一输出"]
    DOC --> OUTPUT
    ANALYTICS --> OUTPUT
    CLARIFY --> OUTPUT
    REJECT --> OUTPUT
```

路由层是有界工作流，不允许 LLM 自循环。最坏情况下只包含一次主判断和一次复核；仍无法确认时停止执行并请求澄清。

## 3. 多模态知识入库流程

```mermaid
flowchart TD
    FILES["knowledge_base/docs"] --> TYPE{"文件类型"}
    TYPE -->|"Markdown"| MD["按标题形成区块"]
    TYPE -->|"PDF"| PDF["逐页提取原生文本和表格"]
    TYPE -->|"图片"| IMG["读取尺寸、格式和原始路径"]

    PDF --> TEXTCHECK{"页面可见文本<br/>是否低于阈值？"}
    TEXTCHECK -->|"否"| PBLOCK["文本/表格区块"]
    TEXTCHECK -->|"是"| RENDER["Poppler 渲染 PNG<br/>失败时 pypdfium2"]
    RENDER --> ENRICH
    IMG --> SIDECAR{"存在 caption.txt<br/>或 ocr.txt？"}
    SIDECAR -->|"是"| SIDETEXT["采用人工旁路文本"]
    SIDECAR -->|"否"| ENRICH["图像增强链"]

    ENRICH --> OCR{"本机有 Tesseract？"}
    OCR -->|"有且识别成功"| OCRTEXT["OCR 文本"]
    OCR -->|"无或识别失败"| VISION{"RAG_ENABLE_VISION=true？"}
    VISION -->|"是"| QWEN["Qwen-VL OCR + 视觉描述<br/>按图像哈希缓存"]
    VISION -->|"否"| REVIEW["保留占位区块<br/>requires_human_review=true"]
    QWEN -. "调用失败" .-> REVIEW

    MD --> DOC["统一 RagDocument"]
    PBLOCK --> DOC
    SIDETEXT --> DOC
    OCRTEXT --> DOC
    QWEN --> DOC
    REVIEW --> DOC

    DOC --> CHUNK["按区块语义边界切块<br/>默认 800 字符 / 120 重叠"]
    CHUNK --> META["保留 source、page、bbox、<br/>modality、block_type、image_path"]
    META --> EMBED["Qwen Embedding"]
    EMBED --> FAISS[("FAISS 索引")]
    META --> JSON[("chunks.json 索引清单")]
```

### 索引自动失效条件

以下任一项变化，旧索引会被判定为过期并在下次向量检索时重建：

- 知识文件内容或旁路文本变化；
- Embedding 模型变化；
- 切块大小或重叠长度变化；
- PDF/OCR/视觉入库配置变化；
- 索引 Schema 版本变化。

## 4. 文档问答流程

```mermaid
sequenceDiagram
    actor User as 用户
    participant App as App
    participant Agent as Agent
    participant Retriever as Retriever
    participant Index as FAISS/Chunks
    participant LLM as Qwen LLM

    User->>App: 提交知识问题
    App->>Agent: question + conversation_context
    Agent->>Agent: 路由、校验、必要时复核
    Agent->>Retriever: contextual query, top_k=3
    Retriever->>Index: Embedding 相似度检索
    alt 向量检索可用
        Index-->>Retriever: 带来源/页码/模态的 chunks
    else 向量或 API 异常
        Retriever->>Retriever: 本地词法检索降级
    end
    Retriever-->>Agent: doc_hits
    Agent->>LLM: 问题 + 会话上下文 + 检索证据
    LLM-->>Agent: 基于证据的回答
    Agent-->>App: summary + doc_hits + route trace
    App-->>User: 回答与可展开的 LLM Context
```

## 5. Text-to-SQL 分析流程

```mermaid
flowchart TD
    Q["分析问题"] --> RETRIEVE["检索业务文档 + 语义视图 Schema"]
    RETRIEVE --> GEN["LLM 生成 DuckDB SQL"]
    GEN --> LINT{"SQL 安全检查"}
    LINT -->|"非 SELECT / 写操作 / 外部表函数 / 非白名单表"| STOP["拒绝执行并返回原因"]
    LINT -->|"通过"| EXEC["只读连接执行"]
    EXEC -->|"成功"| DATA["DataFrame 结果"]
    EXEC -->|"字段或语法错误"| REPAIR["一次 SQL 修复"]
    REPAIR --> RELINT{"重新安全检查"}
    RELINT -->|"失败"| STOP
    RELINT -->|"通过"| REEXEC["再次只读执行"]
    REEXEC -->|"失败"| STOP
    REEXEC -->|"成功"| DATA
    DATA --> SUM["生成业务总结"]
    DATA --> SPEC["推荐图表规格"]
    SPEC --> HTML["生成可下载 HTML 图表"]
    DATA --> MD["生成可下载 Markdown 报告"]
    SUM --> RESULT["统一分析结果"]
    HTML --> RESULT
    MD --> RESULT
```

SQL 安全边界：只接受单条 `SELECT`，只允许语义层白名单对象，拒绝文件读取、远程扫描、扩展数据库等 DuckDB 表函数，并使用只读数据库连接执行。

## 6. 评测与反馈闭环

```mermaid
flowchart LR
    CASES["评测问题集"] --> LEGACY["词法检索"]
    CASES --> VECTOR["Embedding + FAISS"]
    LEGACY --> METRICS["统一指标计算"]
    VECTOR --> METRICS
    METRICS --> DOCM["Document Hit@K"]
    METRICS --> PAGEM["Page Hit@K"]
    METRICS --> MODM["Modality / Block Hit@K"]
    METRICS --> MRR["MRR"]
    METRICS --> ABSTAIN["Abstention Accuracy"]
    DOCM --> REPORT["JSON 评测报告"]
    PAGEM --> REPORT
    MODM --> REPORT
    MRR --> REPORT
    ABSTAIN --> REPORT
    REPORT --> REVIEW["分析失败样本"]
    REVIEW --> IMPROVE["调整数据、切块、元数据、提示词或阈值"]
    IMPROVE --> CASES
```

当前 27 条文本基线：Embedding + FAISS 的 Document Hit@1 为 88.89%，Hit@3 为 96.30%，MRR 为 91.98%。真实 PDF/图片加入后，需要补充页码、模态、区块类型以及不应命中的负样本。

## 7. 关键代码映射

| 能力 | 主要文件 |
| --- | --- |
| Web App | `app.py` |
| CLI | `run_agent.py` |
| 路由、会话、RAG/SQL 编排 | `src/agents/analytics_agent.py` |
| SQL 安全与执行 | `src/sql/sandbox.py`、`src/sql/duckdb_manager.py` |
| 数据资产准备 | `src/data/prepare_olist_assets.py` |
| 文档加载与统一模型 | `src/rag/document_models.py`、`src/rag/loaders/` |
| PDF/OCR/视觉增强 | `src/rag/pdf_renderer.py`、`src/rag/ocr_client.py`、`src/rag/vision_client.py` |
| 切块与检索 | `src/rag/chunker.py`、`src/rag/retriever.py` |
| 检索评测 | `src/rag/evaluation.py`、`src/rag/evaluate_retrieval.py` |
| 图表和报告 | `src/agents/charting.py`、`src/agents/reporting.py` |

## 8. Task 05 可选原生 LangGraph

```mermaid
flowchart TD
    INPUT4["question + bounded conversation"] --> NORMAL4["normalize_input"]
    NORMAL4 --> ROUTE4["existing safe router"]
    ROUTE4 --> VALID4["Graph route guard"]
    VALID4 --> FIVE4{"five deterministic edges"}
    FIVE4 -->|general / clarify / out-of-scope| STATIC4["compatibility nodes"]
    FIVE4 -->|doc_qa| DOC5["native document QA subgraph"]
    FIVE4 -->|sql_analysis| SQL5["native SQL analysis subgraph"]
    STATIC4 --> QUALITY4["quality_gate"]
    DOC5 --> QUALITY4
    SQL5 --> QUALITY4
    QUALITY4 --> FINAL4["serializable result + bounded trace"]
```

两个子图直接调用 Task 02 Services，并共享原有 Prompt 生成逻辑；不再调用完整 Legacy Agent
或二次路由。SQL 修复最多一次且修复后重校验。该 Graph 仍没有 checkpointer、暂停恢复或 HITL；
`app.py` 和 `run_agent.py` 当前仍按 Legacy 流程运行。
