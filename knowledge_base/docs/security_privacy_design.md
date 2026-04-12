# Security Privacy Design

## Read-Only Principle

MVP 只允许执行只读 `SELECT` 查询，拒绝任何写入、删改、授权和外部导出语句。

## Table Whitelist

SQL sandbox 只允许访问项目登记过的 Olist 原始表和规范化视图。

## Metadata-Driven Querying

Text-to-SQL 必须优先依赖 schema metadata，而不是自由猜测表名和字段名。

## Least Privilege

Agent 层仅暴露文档检索、schema 检索、SQL 生成、SQL 检查、SQL 执行和结果总结这几个最小工具。

## Sensitive Data Scope

当前 Olist 数据集不包含高敏感个人标识，但仍应避免输出与业务问题无关的大规模明细记录。
