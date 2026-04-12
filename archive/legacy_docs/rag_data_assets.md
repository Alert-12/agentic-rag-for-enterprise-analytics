# Olist 数据整理到 RAG 可用格式

这一步的目标不是单纯清洗 CSV，而是把 Olist 资产整理成 3 层：

- 结构化分析资产：给 SQL、KPI 和 sandbox 使用
- schema metadata：给 schema 检索和 Text-to-SQL 使用
- 业务知识文档：给文档 RAG 和结果解释使用

## 当前输入资产

- `data/*.csv`: Olist 原始结构化数据
- `ERDiagram.png`: 关系结构参考
- `OlistProject.ipynb`: 你之前做的分析 notebook
- `OlistProject.html`: notebook 导出的报告

## 本次整理后的输出

- `data/processed/parquet/*.parquet`
- `data/processed/metadata/schema_catalog.json`
- `knowledge_base/docs/schema/olist_schema_overview.md`
- `knowledge_base/docs/dataset/olist_prepared_assets.md`
- `knowledge_base/docs/business/olist_analysis_findings.md`

## 为什么这样组织

- parquet 适合 DuckDB 和后续分析查询
- schema catalog 适合做表检索、字段检索和 prompt 拼装
- markdown 文档适合直接被当前的文档检索模块消费

## 建议执行顺序

1. 运行 `python3 -m src.data.prepare_olist_assets`
2. 运行数据注册逻辑，把 parquet 视图注册到 DuckDB
3. 用 notebook 验证 KPI 查询
4. 再把 schema registry 改成优先读取 metadata 文件
