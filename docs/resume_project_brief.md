# Resume Project Brief

## Project Title

`Enterprise Analytics Copilot`

Subtitle:

`An AI copilot for enterprise knowledge Q&A and data analysis, powered by RAG + Agent workflow`

## One-Line Positioning

一个结合 `RAG`、`Agent workflow` 和 `Text-to-SQL` 的企业分析 Copilot 原型，用公开数据和本地知识库模拟企业内部 AI 应用场景。

## Problem Statement

传统分析流程通常要在知识文档、字段说明、SQL 编写和结果解释之间反复切换，效率低，也不适合非技术用户直接使用。

这个项目想验证的是：

- 能否用一个 AI Copilot 把知识问答和分析流程整合到一个入口
- 能否在回答准确性和执行安全之间取得平衡
- 能否把最新的 LLM 应用范式做成可演示的产品原型

## What I Built

我设计并实现了一个面向企业分析场景的 AI Copilot，核心能力包括：

- `Knowledge Q&A`
  基于本地知识库做 RAG 检索和问答
- `Analytics Agent`
  将自然语言问题转成只读 SQL，并通过 DuckDB 执行
- `Clarification Flow`
  对模糊分析问题先澄清，而不是直接生成 SQL
- `Safety Guardrails`
  通过只读约束和白名单控制 SQL 执行边界

## Tech Highlights

- `LLM routing`
  自动识别问答、分析、澄清和超范围请求
- `RAG`
  用文档检索增强 KPI、术语和业务规则回答
- `Agent workflow`
  让模型按步骤调用检索、schema、SQL 和总结能力
- `Text-to-SQL`
  将自然语言分析请求转成 DuckDB SQL
- `AI product prototyping`
  用 Streamlit 构建可演示的 Web Demo

## Why This Is Resume-Friendly

这不是一个只停留在模型调用层的 Demo，而是一段完整的 AI 应用经历：

- 有明确用户场景
- 有完整交互链路
- 有技术选型和安全边界
- 能讲产品设计和工程实现的平衡
- 能直接演示给面试官看

## Resume Bullet Drafts

- Designed and built an `Enterprise Analytics Copilot` using `RAG + Agent workflow`, supporting enterprise knowledge Q&A, business-rule retrieval, and natural-language analytics.
- Implemented an LLM-driven workflow that routes requests into document QA, Text-to-SQL analysis, clarification, or refusal paths to improve control and user experience.
- Built a safe analytics chain with schema retrieval, read-only SQL generation, SQL guardrails, DuckDB execution, and business-summary generation in a Streamlit prototype.
- Used a public ecommerce dataset and local knowledge documents to simulate a realistic internal AI application scenario for enterprise analytics.

## Interview Talking Points

面试里建议重点讲这 4 点：

1. 为什么选这个场景
因为它同时覆盖知识问答和数据分析，很适合展示 AI 应用的复合能力。

2. 为什么用 RAG
因为企业知识和业务规则不能只靠模型记忆，必须先检索再回答。

3. 为什么说它是 Agent
因为系统不是一次性输出，而是根据任务在多个工具之间做流程编排。

4. 为什么这比单纯聊天 Demo 更强
因为它有路由、澄清、安全检查和执行闭环，更接近真实 AI 产品。

## Next-Step Story

如果面试官追问后续演进，可以回答：

- 可以加入更强的检索评估和 reranking
- 可以接入更丰富的数据源和权限体系
- 可以把单用户 Demo 升级成面向团队的 AI Copilot 产品
