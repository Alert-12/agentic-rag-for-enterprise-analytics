# Demo Script

这份脚本用于 3 到 5 分钟内演示 `Olist Analytics Agent MVP`。

目标不是讲完所有代码，而是清楚展示：

1. 这是一个什么系统
2. 它怎么区分文档问答和数据分析
3. 它怎么用 RAG
4. 它怎么安全地生成和执行 SQL

---

## 一、演示前准备

现场开始前，先确认这些命令已经跑通过：

```bash
source .venv/bin/activate
python3 -m src.rag.build_doc_index
python3 testApi.py
```

如果你准备直接在终端演示，再额外确认：

```bash
python3 run_agent.py
```

---

## 二、3 到 5 分钟演示顺序

### 第 1 分钟：先讲项目是什么

你可以直接这样说：

> 这是一个基于 Olist 电商数据的分析智能体原型。  
> 它支持两类核心任务：第一类是 KPI、术语、规则说明这类文档问答；第二类是经营分析问题，比如区域贡献、评分偏低区域识别、支付方式分析。  
> 系统会先判断问题类型，再决定走 RAG 路径还是 SQL 分析路径。

这时建议打开：

- [README.md](/Users/hao/Desktop/RAGAgent/README.md)

你只需要指一下这几个词：

- `doc_qa`
- `sql_analysis`
- `DuckDB`
- `RAG`

不要一开始就讲细节。

---

### 第 2 分钟：演示 RAG 文档问答

终端运行：

```bash
python3 run_agent.py
```

输入问题：

```text
GMV是什么
```

你可以这样讲：

> 这个问题不是去查数据库，而是走文档问答。  
> 系统会先在本地知识库里做向量检索，找到和 GMV 最相关的文档片段，再把这些片段交给千问模型生成答案。

你要引导观众看输出里的几点：

1. `Mode = RAG Doc QA`
2. `Retrieved Docs`
3. 最后的 `Answer`

然后补一句：

> 这说明系统不是让模型裸答，而是先检索知识库，再基于检索结果回答。

如果你想顺手展示知识库文件，可以点开：

- [kpi_handbook.md](/Users/hao/Desktop/RAGAgent/knowledge_base/docs/kpi_handbook.md)

---

### 第 3 分钟：演示向量库是怎么来的

这一步建议打开：

- [04_build_vector_rag_index.ipynb](/Users/hao/Desktop/RAGAgent/notebooks/04_build_vector_rag_index.ipynb)

你可以说：

> 这个 notebook 用来构建本地 RAG 索引。  
> 它会读取 `knowledge_base/docs` 下的 markdown 文档，切成 chunks，做本地向量化，然后写成一个本地索引文件。

然后点明：

- 索引文件在 `data/processed/rag/doc_index.json`
- 这是当前项目的“轻量本地向量库”

如果时间够，你可以现场运行：

```bash
python3 -m src.rag.build_doc_index
```

然后说：

> 所以当我往知识库里加新文档时，只要重建索引，它就能参与 RAG 检索。

---

### 第 4 分钟：演示 SQL 分析链路

继续运行：

```bash
python3 run_agent.py
```

输入问题：

```text
哪些州贡献最高但评分偏低
```

你可以这样讲：

> 这个问题会走 SQL 分析链路。  
> 系统先检索相关 schema 和业务文档，再让千问生成只读 SQL，然后通过 SQL sandbox 做安全检查，最后在 DuckDB 上执行并总结结果。

你要引导观众看输出里的几点：

1. `Mode = SQL Analysis`
2. `Relevant Schema`
3. `Generated SQL`
4. `SQL Safety Check`
5. `Results Preview`
6. `Business Summary`

这一步的关键讲法是：

> 模型不是直接连数据库，而是先生成 SQL，再经过本地 sandbox 检查，最后才允许执行。

---

### 第 5 分钟：收尾总结

你可以这样总结：

> 这个项目最核心的价值，是把“查文档、找字段、写 SQL、解释结果”这条传统分析流程，压缩成了一个最小可运行的 AI 分析闭环。  
> 对定义类问题，系统走 RAG；对分析类问题，系统走 Text-to-SQL 加只读执行；对无关问题，系统直接本地回复。  
> 这说明它不是单纯聊天机器人，而是一个最小的分析智能体原型。

---

## 三、推荐现场演示问题

### 文档问答

优先推荐：

- `GMV是什么`
- `KPI是什么`
- `Olist 是什么公司`

为什么推荐：

- 命中稳定
- 输出短
- 容易讲清楚 RAG

### SQL 分析

优先推荐：

- `哪些州贡献最高但评分偏低`
- `不同支付方式的支付金额分布如何`
- `哪些商品类目销量和GMV最高`

为什么推荐：

- 结果比较直观
- 能展示 schema 检索、SQL 生成和 sandbox

---

## 四、不建议现场演示的问题

- `最近30天...`
- `本月...`
- `上周...`

原因：

- Olist 是历史数据集
- 当前真实日期和数据时间不一致
- 容易查出空结果，影响展示效果

也不建议演示：

- `你是谁`
- `你好`

因为这类问题太简单，不能体现 RAG 或 SQL 分析价值。

---

## 五、如果被追问“为什么这么设计”

你可以直接说：

> 因为不是所有问题都应该交给大模型。  
> 能在本地稳定完成的就本地做，比如闲聊和 SQL 安全控制；  
> 需要自然语言生成、SQL 生成和结果解释的部分，再交给 LLM。  
> 这样可以同时兼顾成本、速度、稳定性和安全性。

---

## 六、如果时间只有 2 分钟

只做这两步：

1. 演示 `GMV是什么`
2. 演示 `哪些州贡献最高但评分偏低`

然后用一句话收尾：

> 一个问题走 RAG，一个问题走 SQL 分析，这两条链路合起来就是这个项目的最小闭环。
