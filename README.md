# Olist Analytics Agent MVP

这是一个面向 `Olist` 电商数据集的最小可闭环分析智能体原型。

它的核心目标是把下面这条传统分析流程压缩成一个统一入口：

1. 用户提问
2. 系统判断问题类型
3. 检索知识或 schema
4. 生成回答或 SQL
5. 安全执行查询
6. 输出最终结果

当前项目重点验证两条主链路：

- `doc_qa`
  用于 KPI 定义、术语解释、规则说明、公司背景问答

- `sql_analysis`
  用于经营分析问题，例如区域贡献、评分偏低、支付结构、品类表现

同时还保留一条轻量兜底路由：

- `general`
  用于闲聊、身份说明和超出范围问题

---

## 1. 当前系统在做什么

你可以把这个项目理解成一个最小版的企业分析智能体。

它不是单纯聊天机器人，也不是单纯 SQL 生成器，而是一个会根据问题选择不同处理方式的系统：

- 概念/定义问题 -> 本地 RAG 检索 + LLM 回答
- 数据分析问题 -> schema 检索 + Text-to-SQL + SQL sandbox + DuckDB 执行 + LLM 总结
- 闲聊/身份问题 -> 本地直接回答

---

## 2. 项目结构

项目当前只保留 3 层。

### 数据层

数据源只使用 Olist 原始 CSV，本地分析库使用 DuckDB。

原始表：

- `orders`
- `order_items`
- `order_payments`
- `order_reviews`
- `customers`
- `products`
- `sellers`
- `category_translation`

规范化视图：

- `fact_orders`
- `fact_order_items`
- `fact_payments`
- `fact_reviews`
- `dim_customers`
- `dim_products`
- `dim_sellers`

生成产物位于：

- `data/processed/raw_parquet/`
- `data/processed/views_parquet/`
- `data/processed/metadata/schema_catalog.json`
- `data/processed/analytics.duckdb`

### 知识层

知识库文档位于：

- `knowledge_base/docs/`

当前知识库包括：

- `kpi_handbook.md`
- `orders_data_dictionary.md`
- `business_glossary.md`
- `growth_faq.md`
- `security_privacy_design.md`
- `olist_company_overview_for_rag.md`
- `olist_envios_rules_for_rag.md`

本地 RAG 索引位于：

- `data/processed/rag/doc_index.json`

### Agent 层

Agent 层的核心能力包括：

- `search_docs`
- `search_schema`
- `generate_sql`
- `lint_sql`
- `run_sql`
- `summarize_results`

当前问题路由分为：

- `general`
- `doc_qa`
- `sql_analysis`

---

## 3. 当前运行逻辑

### 路由 1：general

适用于：

- `你是谁`
- `你好`
- `你能做什么`

这类问题不会调用 LLM，也不会查数据库，而是本地直接返回系统说明。

### 路由 2：doc_qa

适用于：

- `KPI是什么`
- `GMV是什么意思`
- `客单价怎么定义`
- `Olist 是什么公司`
- `Envios 支持什么物流规则`

执行流程：

1. 本地检索知识库
2. 读取最相关的文档 chunks
3. 把问题和 chunks 一起交给千问
4. 生成自然语言回答

当前这条链路已经是“本地向量检索 + LLM 生成”的 RAG 形态。

### 路由 3：sql_analysis

适用于：

- `哪些州贡献最高但评分偏低`
- `不同支付方式的支付金额分布如何`
- `哪些商品类目销量和GMV最高`
- `延迟交付是否影响评分`

执行流程：

1. 准备 Olist 数据资产
2. 初始化 DuckDB
3. 检索相关文档
4. 检索 schema metadata
5. 让千问生成只读 SQL
6. 用 SQL sandbox 检查 SQL
7. 在 DuckDB 执行
8. 让千问生成 business summary

---

## 4. 当前保留的主要文件

### 运行入口

- [run_agent.py](/Users/hao/Desktop/RAGAgent/run_agent.py)
  命令行主入口，最适合直接演示

- [testApi.py](/Users/hao/Desktop/RAGAgent/testApi.py)
  用来验证千问 API 是否连通

### 核心代码

- [src/config.py](/Users/hao/Desktop/RAGAgent/src/config.py)
  配置读取与路径解析

- [src/agents/analytics_agent.py](/Users/hao/Desktop/RAGAgent/src/agents/analytics_agent.py)
  问题路由、RAG 问答、SQL 分析主逻辑

- [src/llm/qwen_client.py](/Users/hao/Desktop/RAGAgent/src/llm/qwen_client.py)
  千问 API 调用封装

- [src/prompts/system_prompts.py](/Users/hao/Desktop/RAGAgent/src/prompts/system_prompts.py)
  文档问答、SQL 生成、结果总结的系统提示词

- [src/data/prepare_olist_assets.py](/Users/hao/Desktop/RAGAgent/src/data/prepare_olist_assets.py)
  Olist 数据准备、parquet 输出、metadata 生成

- [src/sql/duckdb_manager.py](/Users/hao/Desktop/RAGAgent/src/sql/duckdb_manager.py)
  DuckDB 初始化和视图注册

- [src/sql/sandbox.py](/Users/hao/Desktop/RAGAgent/src/sql/sandbox.py)
  SQL 安全检查和只读执行

- [src/rag/doc_index.py](/Users/hao/Desktop/RAGAgent/src/rag/doc_index.py)
  文档切块、本地向量索引构建与检索

- [src/rag/build_doc_index.py](/Users/hao/Desktop/RAGAgent/src/rag/build_doc_index.py)
  手动重建 RAG 索引入口

- [src/rag/schema_registry.py](/Users/hao/Desktop/RAGAgent/src/rag/schema_registry.py)
  schema metadata 读取与 schema 检索

### 当前建议保留的 notebook

- [notebooks/03_agent_workflow_demo.ipynb](/Users/hao/Desktop/RAGAgent/notebooks/03_agent_workflow_demo.ipynb)
  用来展示完整 Agent 工作流

- [notebooks/04_build_vector_rag_index.ipynb](/Users/hao/Desktop/RAGAgent/notebooks/04_build_vector_rag_index.ipynb)
  用来展示本地 RAG 向量索引构建过程

### 项目说明文档

- [docs/project_report.md](/Users/hao/Desktop/RAGAgent/docs/project_report.md)
  完整项目总结

- [docs/interview_qa.md](/Users/hao/Desktop/RAGAgent/docs/interview_qa.md)
  面试答题卡

- [docs/demo_script.md](/Users/hao/Desktop/RAGAgent/docs/demo_script.md)
  3 到 5 分钟演示脚本

---

## 5. 已归档内容

旧版 notebook、早期方案文档和辅助材料已经移动到：

- `archive/legacy_notebooks/`
- `archive/legacy_docs/`
- `archive/assets/`

这些内容不参与当前主链路运行，但仍保留作参考。

---

## 6. 环境配置

建议在虚拟环境中运行：

```bash
cd /Users/hao/Desktop/RAGAgent
source .venv/bin/activate
pip install -r requirements.txt
```

将 [`.env.example`](/Users/hao/Desktop/RAGAgent/.env.example) 复制为 [`.env`](/Users/hao/Desktop/RAGAgent/.env)，并至少配置：

```env
QWEN_API_KEY=your_dashscope_api_key
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL=qwen-plus
QWEN_ENABLE_THINKING=false
QWEN_TIMEOUT_SECONDS=60
OLIST_DATA_DIR=./data
PROCESSED_DATA_DIR=./data/processed
DOCS_DIR=./knowledge_base/docs
RAG_INDEX_DIR=./data/processed/rag
```

---

## 7. 如何运行

### 步骤 1：验证模型连通

```bash
python3 testApi.py
```

### 步骤 2：如果你改了知识库文档，先重建索引

```bash
python3 -m src.rag.build_doc_index
```

### 步骤 3：运行完整 Agent

```bash
python3 run_agent.py
```

系统会自动：

1. 准备 Olist 结构化数据
2. 初始化 DuckDB
3. 判断问题类型
4. 执行 `general` / `doc_qa` / `sql_analysis`

---

## 8. 推荐演示问题

### 文档问答

- `GMV是什么`
- `KPI是什么`
- `客单价怎么定义`
- `Olist 是什么公司`
- `Envios 支持什么物流规则`

### 数据分析

- `哪些州贡献最高但评分偏低`
- `不同支付方式的支付金额分布如何`
- `哪些商品类目销量和GMV最高`
- `延迟交付是否影响评分`

### 不建议现场演示的问题

- `最近30天...`
- `本月...`
- `上周...`

因为 Olist 是历史数据集，和当前真实日期不一致，容易得到空结果。

---

## 9. 当前系统的设计原则

这个项目不是“所有问题都交给大模型”，而是做了分工：

- 能本地稳定完成的，就本地做
- 需要自然语言生成、SQL 生成和结果解释的，再交给 LLM

对应关系如下：

- `general`
  本地直接回答

- `doc_qa`
  本地检索 + LLM 回答

- `sql_analysis`
  本地检索/执行/安全控制 + LLM 生成/总结

这样设计的原因是：

- 降低成本
- 提高速度
- 提高稳定性
- 提高安全性

---

## 10. 当前已验证能力

下面这些能力已经本地验证通过：

- Olist 数据准备
- DuckDB 初始化
- schema 检索
- 文档向量索引构建
- 本地 RAG 检索
- SQL sandbox 检查
- SQL 执行
- `general` / `doc_qa` / `sql_analysis` 三类路由

依赖千问 API 的部分需要你本地带真实 key 继续验证：

- 文档问答最终回答
- SQL 生成
- 结果总结

---

## 11. 一句话总结

这个项目最核心的价值是：

**把“查文档、找字段、写 SQL、解释结果”这条传统分析流程，压缩成一个最小可运行的 AI 分析闭环。**
