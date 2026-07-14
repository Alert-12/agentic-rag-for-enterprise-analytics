# Interview QA

这份文档用于帮助你介绍这个项目，并回答常见面试问题。

每个问题都分成三部分：

- `短答版`：适合先快速回答
- `项目版`：结合你自己的项目
- `可直接说`：可以在面试中直接复述

---

## 1. 这个项目是什么

### 短答版

这是一个面向企业知识问答和数据分析场景的 AI Copilot 原型，我用 Olist 公开数据做 Demo 数据集。

### 项目版

它把知识问答、Text-to-SQL、DuckDB 查询和结果总结串成了一个最小可闭环系统。  
用户提问后，系统会先判断问题类型，再决定走文档 RAG 路径还是 SQL 分析路径。

### 可直接说

> 我做的是一个 Enterprise Analytics Copilot 原型，用公开的 Olist 数据和本地知识库来模拟企业内部 AI 应用场景。它可以处理两类核心任务，一类是 KPI 定义、业务术语、规则说明这类知识问答，另一类是经营分析问题，比如区域贡献、支付方式分析、评分偏低区域识别。系统会先判断问题类型，再选择 RAG 检索或者 Text-to-SQL 分析链路。

---

## 2. 为什么要做这个项目

### 短答版

我想验证 AI 能不能把传统分析流程自动化。

### 项目版

传统分析一般要经历：

1. 找指标定义
2. 找表和字段
3. 写 SQL
4. 跑查询
5. 解释结果

我想把这条链路尽量压缩成一个统一入口。

### 可直接说

> 我做这个项目的出发点是，传统分析流程其实很碎，业务先提问题，分析师再去查文档、查字段、写 SQL、解释结果。我想验证能不能把这整条流程放进一个最小可运行的 AI 分析闭环里，让系统自动完成一部分重复工作。

---

## 3. 这个项目的核心技术栈是什么

### 短答版

- Python
- Olist CSV
- DuckDB
- 本地 RAG
- 千问 API

### 项目版

结构化数据用 Olist CSV 作为 demo dataset，查询引擎用 DuckDB，知识问答走 embedding + FAISS + metadata rerank + 千问回答，数据分析走 schema 检索 + Text-to-SQL + SQL sandbox + 结果总结。

### 可直接说

> 我的核心技术栈比较轻量：我用 Olist CSV 作为 demo dataset，分析库是 DuckDB，知识问答是 embedding 检索、FAISS 本地索引、metadata rerank 加千问生成，数据分析是 schema retrieval、Text-to-SQL、SQL sandbox 和结果总结。整体是一个面向 AI 应用演示的单 Agent workflow 方案。

---

## 4. 什么是 RAG

### 短答版

RAG 是先检索资料，再让模型基于资料生成答案。

### 项目版

在这个项目里，RAG 主要用来处理 KPI 定义、业务术语、公司背景、物流规则这些问题。  
系统不会让模型直接凭空回答，而是先从知识库里找相关 chunks，再把这些 chunks 连同问题一起发给千问。

### 可直接说

> RAG 就是 Retrieval-Augmented Generation，中文叫检索增强生成。简单说，就是不让模型裸答，而是先检索相关资料，再让模型基于这些资料生成答案。在我的项目里，RAG 主要用在 KPI 定义、规则说明和业务术语问答上。

---

## 5. 你的 RAG 是怎么实现的

### 短答版

先切文档，再做本地向量检索，再把命中文档发给模型。

### 项目版

流程是：

1. 读取 `knowledge_base/docs/*.md`
2. 按标题、section 和 overlap 切 chunk
3. 调用阿里云 embedding API 为每个 chunk 生成向量
4. 把向量写入本地 `FAISS` index
5. 把 chunk metadata 写入 `chunks.json`
6. 用户提问时先对 query 做 embedding
7. 用 `FAISS` 召回候选 chunks
8. 再用 metadata 和 lexical overlap 做轻量 rerank
9. 把 top-k chunks 发给千问生成答案

### 可直接说

> 我的 RAG 实现分成两部分。第一部分是离线构建索引：读取 markdown 文档，切成 chunk，调用 embedding API 生成向量，再写入本地 FAISS 索引，同时把 metadata 存到 `chunks.json`。第二部分是在线检索：用户提问后，先把 query 做 embedding，再用 FAISS 召回候选 chunk，之后做一层 metadata rerank，最后取 top-k 片段作为上下文交给千问回答。

---

## 6. 你这里的“向量库”是怎么搭的

### 短答版

我做的是一个本地 FAISS 向量索引，不是外部托管向量数据库。

### 项目版

我现在已经接了真实 embedding 和 FAISS，本地存储拆成两部分：

- 文档切块
- embedding API 生成向量
- 向量写入 `doc_chunks.faiss`
- metadata 写入 `chunks.json`
- 检索时先 FAISS recall，再做 metadata rerank

这样已经具备了一个完整的本地向量检索链路。

### 可直接说

> 这个项目里的向量库不是外部托管服务，而是本地 FAISS 实现。我把知识文档切块后调用 embedding API 生成向量，把向量写到 `doc_chunks.faiss`，再把文本和标题等 metadata 写到 `chunks.json`。检索时会把用户问题也做 embedding，先用 FAISS 召回，再做一层 metadata rerank，最后找到最相关的 chunk。

---

## 7. 为什么不用真正的向量数据库

### 短答版

因为当前文档量不大，本地 FAISS 已经足够，先保证闭环比先上外部基础设施更重要。

### 项目版

文档量还不大，本地 `FAISS + chunks.json` 已经够用。
而且我更想先验证：

- 知识库是否有效
- 检索质量是否足够
- RAG 是否能改善回答

### 可直接说

> 我没有一开始就上外部托管向量数据库，主要是因为这个项目目标是做一个可演示的 AI Copilot 原型。文档量不大，本地 FAISS 索引已经足够完成闭环。对我来说，更重要的是先验证 RAG 链路和产品体验是否成立，而不是先堆复杂基础设施。如果后面扩展到更大文档库，我会优先升级成更完整的向量服务方案。

---

## 8. 什么是 Agent

### 短答版

Agent 就是会根据任务选择工具的 AI 系统。

### 项目版

我这个项目不是复杂多 Agent 系统，而是一个单 Agent 路由系统。  
它能判断：

- 闲聊问题
- 文档问答问题
- SQL 分析问题
- 需要澄清的问题
- 超范围问题

然后走不同工具链。

### 可直接说

> 我对 Agent 的理解不是一定要多 Agent 协作，而是系统能根据任务目标做工具选择。在我的项目里，Agent 会先做问题路由，把问题分成 general、doc_qa、sql_analysis、clarification_needed 和 out_of_scope 五类，然后分别调用不同模块。这已经是一个最小可用的 Agent 形态了。

---

## 9. 你的 Agent 怎么工作

### 短答版

先路由，再调工具，再组装输出。

### 项目版

当前五类路由：

- `general`
- `doc_qa`
- `sql_analysis`
- `clarification_needed`
- `out_of_scope`

对应五套执行逻辑：

- `general`：本地直接回答
- `doc_qa`：RAG 检索 + LLM 生成
- `sql_analysis`：schema 检索 + SQL 生成 + SQL 检查 + 执行 + 总结
- `clarification_needed`：返回澄清问题，不进入 SQL
- `out_of_scope`：直接拒答，不进入文档或 SQL 链路

### 可直接说

> 我这个 Agent 的工作方式可以概括成三步：先做问题路由，再调用对应工具，最后统一输出结果。比如概念定义问题会走文档检索，数据分析问题会走 SQL 链路，问题太模糊时会先要求澄清，超出范围的问题会直接拒答，不再误触发 SQL。

---

## 10. 什么是 Prompt Engineering

### 短答版

Prompt Engineering 就是把任务边界和要求讲清楚给模型。

### 项目版

我的 prompt 主要用在三类任务：

- 文档问答
- SQL 生成
- 结果总结

重点不是“写得很炫”，而是让模型：

- 更安全
- 更稳定
- 更符合业务口径

### 可直接说

> 我理解的 prompt engineering 不是写很复杂的模板，而是把任务目标、边界、输入上下文和输出格式讲清楚。在这个项目里，我重点约束了三类 prompt：文档问答 prompt、SQL 生成 prompt 和结果总结 prompt。这样可以减少模型乱猜、乱写 SQL 或解释偏掉的情况。

---

## 11. 什么是 Text-to-SQL

### 短答版

就是把自然语言问题转成 SQL。

### 项目版

比如用户问：

`哪些州贡献最高但评分偏低`

系统会结合：

- 文档上下文
- schema metadata
- 安全约束

让模型生成 DuckDB 可执行的只读 SQL。

### 可直接说

> Text-to-SQL 就是把自然语言问题变成数据库查询语句。在我的项目里，这个过程不是裸生成，而是先给模型相关文档和 schema metadata，再生成只读 SQL，然后再经过 sandbox 检查后执行。

---

## 12. 你怎么提高 Text-to-SQL 的稳定性

### 短答版

我用了文档上下文、schema metadata 和 SQL sandbox 三层约束。

### 项目版

主要做了这些事：

- 先检索 schema，不让模型瞎猜表和字段
- 用业务文档补充口径
- 在 prompt 中要求只生成只读 SQL
- 用 sandbox 限制只允许 `SELECT`
- 对“高贡献”这类模糊概念补结构化定义

### 可直接说

> 为了提高 Text-to-SQL 的稳定性，我没有直接把问题丢给模型，而是加了三层保护：第一层是 schema retrieval，第二层是业务文档上下文，第三层是 SQL sandbox。除此之外，我还把像“高贡献”这类模糊业务概念结构化，避免模型随便定义阈值。

---

## 13. 为什么要做 Schema Retrieval

### 短答版

因为模型如果不知道表和字段，就容易乱编。

### 项目版

我把表结构、字段类型、表描述、业务用途写成 `schema_catalog.json`，让模型先理解数据结构，再写 SQL。

### 可直接说

> Schema retrieval 的作用是先给模型正确的数据结构上下文，避免它幻想表名和字段。在我的项目里，schema metadata 存在 `schema_catalog.json` 里，模型在生成 SQL 前会先拿到这些信息。

---

## 14. 什么是 Metadata

### 短答版

Metadata 就是描述数据的数据。

### 项目版

比如：

- 表名
- 字段名
- 字段类型
- 表描述
- 表能回答什么业务问题

这些都属于 metadata。

### 可直接说

> 在这个项目里，metadata 主要指 schema catalog。它不是原始数据本身，而是描述这些数据的数据，比如表名、字段类型、业务含义和支持的分析问题。它在 Agent 和数据层之间起到了桥梁作用。

---

## 15. 为什么用 DuckDB

### 短答版

因为这是本地分析原型，DuckDB 轻、快、适合查 parquet。

### 项目版

我不用 MySQL/PostgreSQL 的原因是：

- 不需要事务系统
- 不需要服务端部署
- 主要场景是分析型查询

DuckDB 非常适合这个阶段。

### 可直接说

> 我用 DuckDB 是因为这个项目是分析型 MVP，不是事务系统。DuckDB 可以直接查本地 parquet，不需要单独起数据库服务，特别适合 notebook、原型验证和本地 SQL 分析场景。

---

## 16. 什么是 SQL Sandbox

### 短答版

SQL Sandbox 是一层 SQL 安全控制。

### 项目版

它主要做：

- 只允许 `SELECT`
- 拒绝危险语句
- 限制白名单表和视图

这样模型就不能随意执行危险操作。

### 可直接说

> SQL sandbox 可以理解成数据库前面的一层安全门。因为模型会生成 SQL，如果不做限制，它可能查错表或者写出危险语句。所以我在执行前做了 lint，只允许只读 SELECT，并限制只能访问白名单对象。

---

## 17. 这个项目的数据准备做了什么

### 短答版

把 Olist 原始 CSV 变成 Agent 可消费的结构化资产。

### 项目版

包括：

- 原始表读取
- parquet 输出
- 规范化视图生成
- metadata 生成
- DuckDB 视图注册

### 可直接说

> 数据准备这一层我没有做成很重的数仓工程，而是做了一个轻量 ETL。目标是把 Olist 原始 CSV 转成 parquet、规范化视图和 schema metadata，让上层 Agent 能稳定检索和查询。

---

## 18. 这个项目最大的亮点是什么

### 短答版

把 RAG、Text-to-SQL 和 SQL 安全执行串成了一个统一入口。

### 项目版

我觉得最有价值的地方是：

- 它不是单纯文档问答
- 也不是单纯 SQL 生成
- 而是把“知识检索 + 数据分析 + 安全执行”整合进一个最小闭环

### 可直接说

> 我觉得这个项目最大的亮点是，它不是孤立地做一个 RAG demo，也不是孤立地做一个 Text-to-SQL demo，而是把知识检索、结构化分析和 SQL 安全控制放进了同一个分析流程里，更接近真实企业分析智能体的形态。

---

## 19. 这个项目目前的不足是什么

### 短答版

- 向量检索已经升级，但文档规模还不大
- 路由还是轻量 LLM classifier
- SQL 生成仍然依赖 prompt

### 项目版

目前的边界主要有：

- 当前还是本地 `FAISS + chunks.json`，不是托管向量服务
- rerank 还是轻量规则增强，不是单独 reranker 模型
- 复杂问题的路由还可以继续细化
- 结果解释还依赖模型质量

### 可直接说

> 这个项目现在是一个面向面试和演示场景的 AI Copilot 原型，所以我很清楚它的边界。比如向量检索虽然已经升级成真实 embedding 加 FAISS，但文档规模还不大，rerank 还是轻量规则增强，Text-to-SQL 也仍然受 prompt 质量影响。后续如果继续做，我会优先补更强的 rerank、测试和评测体系。

---

## 20. 如果继续做下去，你会怎么升级

### 短答版

- 增强 rerank 和评测
- 视规模引入更正式的向量服务
- 优化问题分类
- 增加测试

### 项目版

最优先的方向是：

1. 在现有 `embedding + FAISS` 基础上补更强的 rerank
2. 视文档规模决定是否升级到 Chroma / pgvector 等更正式的向量服务
3. 把路由继续细化，或者补多轮澄清
4. 加自动测试和 smoke test

### 可直接说

> 如果继续迭代，我会优先做三件事。第一，在现有 embedding 加 FAISS 的基础上补更强的 rerank 和评测。第二，把当前问题分类继续细化，补多轮澄清能力。第三，加测试和 smoke test，让这套系统从 demo 更进一步走向工程化。

---

## 21. 用一句话总结这个项目

### 可直接说

> 这个项目最核心的价值，是把“查文档、找字段、写 SQL、解释结果”这条传统分析流程，压缩成了一个最小可运行的 AI 分析闭环。
