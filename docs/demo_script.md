# Demo Script

这份脚本用于 3 到 5 分钟内演示 `Enterprise Analytics Copilot`。

目标不是讲完全部代码，而是讲清楚这 4 件事：

1. 这是一个什么 AI 应用
2. 它怎么把 `RAG` 用在企业知识问答里
3. 它怎么把 `Agent workflow` 用在分析任务里
4. 它为什么既像 AI 应用 Demo，又适合做简历项目

## 演示前准备

先确认这些命令能跑通：

```bash
cd /Users/hao/Desktop/RAGAgent
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m src.rag.build_doc_index
python3 -m streamlit run app.py
```

## 3 到 5 分钟演示顺序

### 第 1 分钟：项目定位

开场建议这样说：

> 这是一个 `Enterprise Analytics Copilot`，我用公开的 Olist 数据和本地知识库模拟企业内部 AI Copilot 场景。
> 它支持两类核心能力：一类是基于 RAG 的知识问答，另一类是基于 Agent workflow 的自然语言分析。
> 系统会先理解用户意图，再自动决定走知识检索、SQL 分析、澄清提问还是拒答。

### 第 2 分钟：演示 RAG 文档问答

建议问题：

```text
GMV是什么
```

或者：

```text
Envios 支持上门揽收吗
```

讲解重点：

- 这是 `doc_qa`
- 系统先从本地知识库检索文档片段
- 再把问题和检索上下文交给模型生成答案

让观众看页面里的：

- `Mode`
- `Route confidence`
- `LLM Context`
- `Retrieved Docs`

可补一句：

> 这里体现的是 RAG，不是让模型脱离企业知识直接裸答。

### 第 3 分钟：演示 Analytics Agent

建议问题：

```text
哪些州贡献最高但评分偏低
```

或者：

```text
不同支付方式的支付金额分布如何
```

讲解重点：

- 这是 `sql_analysis`
- 系统会检索 schema 和业务文档
- 然后由 LLM 生成只读 SQL
- 再经过 SQL safety check
- 最后在 DuckDB 上执行并输出业务总结

让观众看页面里的：

- `Relevant Schema`
- `Generated SQL`
- `SQL Safety Check`
- `Results Preview`
- `Business Summary`

可补一句：

> 我把 Agent 定义成一个基于 LLM 的工作流编排器，而不是多 Agent 系统。它的核心是根据任务选择工具并执行闭环。

### 第 4 分钟：演示产品意识

建议问题：

```text
最近增长怎么样
```

讲解重点：

- 这个问题不够明确
- 系统不会直接生成 SQL
- 会先发起澄清，体现 human-in-the-loop 思路

再补一个超范围例子：

```text
帮我订机票
```

说明：

- 系统会拒答
- 这体现了作用域边界，而不是把所有输入都硬处理

### 第 5 分钟：总结价值

收尾建议这样说：

> 这个项目的重点不是重型基础设施，而是把 `RAG`、`Agent workflow`、`Text-to-SQL` 和产品体验结合成一个可演示的 AI Copilot。
> 它适合企业知识问答和分析辅助场景，也能体现我对最新 LLM 应用范式、AI 产品设计和安全边界的理解。

## 推荐现场问题

- `GMV是什么`
- `Envios 支持上门揽收吗`
- `哪些州贡献最高但评分偏低`
- `不同支付方式的支付金额分布如何`
- `最近增长怎么样`
- `帮我订机票`

## 简历话术提示

如果面试官问“为什么这个项目适合写进简历”，建议直接回答：

> 因为它不是单点技术实验，而是一个完整的 AI 应用原型。我既实现了 RAG 和 Agent workflow，也考虑了产品侧的路由、澄清、拒答、图表推荐、数据报告和演示体验。
