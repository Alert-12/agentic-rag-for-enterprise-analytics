# Enterprise Analytics Copilot Baseline

> 记录日期：2026-07-14
>
> 工作目录：`/Users/hao/Desktop/RAGAgent`
>
> 分支：`upgrade/00-repo-baseline`

## 1. 环境与安装

- 操作系统/Shell：macOS，zsh。
- Python：3.13.7。
- pip：26.0.1。
- 当前虚拟环境：`/Users/hao/Desktop/RAGAgent/.venv`。
- 依赖声明：根目录 `requirements.txt`，仅使用最低版本约束；无 lock file、
  `pyproject.toml` 或受支持 Python 版本声明。
- `pip check`：通过，无损坏依赖。

从当前仓库安装：

```bash
cd /Users/hao/Desktop/RAGAgent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

本次验证统一直接使用 `.venv/bin/python`，避免依赖 shell 是否已经激活虚拟环境。

### 关键依赖实测版本

| 包 | 当前版本 |
| --- | ---: |
| openai | 2.30.0 |
| python-dotenv | 1.2.2 |
| numpy | 2.4.4 |
| faiss-cpu | 1.14.3 |
| pandas | 3.0.2 |
| duckdb | 1.5.1 |
| sqlglot | 30.2.1 |
| pyarrow | 23.0.1 |
| streamlit | 1.56.0 |
| pdfplumber | 0.11.10 |
| pypdfium2 | 5.11.0 |
| Pillow | 12.2.0 |

## 2. 可重复运行命令

### 完整单元测试（离线，无付费模型调用）

```bash
cd /Users/hao/Desktop/RAGAgent
.venv/bin/python -m unittest discover -s tests -v
```

本次结果：

- 运行：46；
- 通过：46；
- 失败：0；
- 错误：0；
- 跳过：0；
- `unittest` 报告耗时：0.377 秒。

部分用例会把 Mock 注入的分类器或 DuckDB 异常以 traceback 记录到测试输出，目的是验证
确定性降级和一次 SQL 修复。这些日志不是测试失败。

### Python 语法/字节码检查（离线）

```bash
.venv/bin/python -m compileall -q app.py run_agent.py src tests
```

本次结果：通过。

### 依赖一致性（离线）

```bash
.venv/bin/python -m pip check
```

本次结果：`No broken requirements found.`

### 数据资产、DuckDB 与只读 SQL smoke test（离线）

```bash
.venv/bin/python - <<'PY'
from src.data.prepare_olist_assets import prepare_olist_assets
from src.sql.duckdb_manager import initialize_duckdb
from src.sql.sandbox import run_sql

prepare_olist_assets()
initialize_duckdb()
print(run_sql("select count(*) as row_count from fact_orders"))
PY
```

本次结果：8 个 raw table、7 个 semantic view、15 个 DuckDB 注册对象，
`fact_orders` 为 99,441 行，查询经 SQLGlot 与只读 DuckDB 执行成功。

### Streamlit

```bash
.venv/bin/python -m streamlit run app.py
```

该命令是产品入口，但本任务没有进行浏览器级端到端验证；完整问答会依赖外部 Qwen API。

### CLI

```bash
.venv/bin/python run_agent.py
```

CLI 会等待交互输入并调用外部 Qwen Chat API，本任务没有把生成式回答结果作为确定性 baseline。

## 3. 检索质量 Baseline

数据集：`tests/rag_eval_questions.json`，共 27 条，`top_k=3`。

数据集限制：27 条全部是 `should_retrieve=true` 的文本问答；没有 case ID、负样本、
`expected_pages`、`expected_modalities` 或 `expected_block_types`。因此页码、模态、区块类型和
abstention 指标在本次报告中均为 `null`。

### Legacy TF-IDF（完全离线）

```bash
.venv/bin/python -m src.rag.evaluate_retrieval \
  --dataset tests/rag_eval_questions.json \
  --mode legacy \
  --top-k 3 \
  --output /tmp/ragagent-task00-legacy.json
```

| 指标 | 本次实测 |
| --- | ---: |
| Document Hit@1 | 59.26% |
| Document Hit@3 | 77.78% |
| MRR | 67.90% |

### Embedding + FAISS（需要外部 API）

```bash
.venv/bin/python -m src.rag.evaluate_retrieval \
  --dataset tests/rag_eval_questions.json \
  --mode vector \
  --top-k 3 \
  --output /tmp/ragagent-task00-vector.json
```

本次环境已配置 Embedding 密钥且索引存在；命令成功调用 Qwen Embedding API。没有输出或记录
任何密钥值。

| 指标 | 本次实测 |
| --- | ---: |
| Document Hit@1 | 88.89% |
| Document Hit@3 | 96.30% |
| MRR | 91.98% |

如果没有 `QWEN_EMBEDDING_API_KEY`（或回退用的 `QWEN_API_KEY`），只能可靠运行 Legacy
评测；Vector 评测不能记为通过或沿用旧指标。

## 4. 启动性能快照

以下是在当前本机、已有原始 CSV 和本地文件系统上单次测量，未预热多次，不能视为生产 SLO：

| 操作 | 本次耗时 |
| --- | ---: |
| `prepare_olist_assets()` | 1.2701 秒 |
| `initialize_duckdb()` | 0.0163 秒 |
| `select count(*) from fact_orders`（含 lint/连接） | 0.0184 秒 |

当前代码没有模型阶段的结构化耗时、Token 或成本追踪，因此本任务不声称已建立 Chat、
Embedding 或端到端 P50/P95 baseline。

## 5. 测试覆盖现状

| 测试文件 | 覆盖重点 |
| --- | --- |
| `test_router_classifier.py` | 路由校验、一次 verifier、降级、澄清和越界阻断 |
| `test_conversation_memory.py` | 最近会话上下文、追问路由和 SQL 口径继承 |
| `test_analytics_prompts.py` | SQL、修复和总结 Prompt 约束 |
| `test_sql_sandbox.py` | 外部表函数拒绝、CTE allowlist |
| `test_semantic_sql_boundary.py` | raw table 拒绝和 view-only Schema 检索 |
| `test_sql_repair.py` | 首次失败后一次修复与重新安全检查 |
| `test_multimodal_ingestion.py` | Markdown/PDF/图片加载、切块元数据和索引元数据 |
| `test_ocr_vision_evaluation.py` | OCR/视觉降级、缓存、PDF 渲染和多模态评测计算 |
| `test_output_artifacts.py` | 图表、州地图、报告及 SQL 分析 artifact 集成 |

当前没有浏览器 E2E、真实 Chat API 回归、负载测试、SQL 业务结果 Golden Set、路由数据集
准确率、最终回答评测或 CI 门禁。

## 6. 格式化、Lint 与类型检查

仓库没有 `pyproject.toml`、Ruff/Black/Mypy/Pyright 配置、pre-commit 或 CI workflow，
`requirements.txt` 也没有声明对应开发依赖。因此 Task 00 没有把机器全局安装的工具默认规则
当作项目门禁，也没有为通过任意默认格式而重写现有代码。

Task 01 应把真实可执行的质量命令写入 `AGENTS.md`；后续任务再将其接入 CI。

## 7. 外部 API 与系统工具边界

| 能力 | 离线可运行 | 外部/系统要求 |
| --- | --- | --- |
| 单元测试 | 是 | Mock 模型调用；临时测试文件 |
| Legacy 检索评测 | 是 | 无 |
| Vector 检索评测 | 否 | Qwen Embedding API 与密钥 |
| 路由、Doc QA、SQL 生成/修复、总结 | 否 | Qwen Chat API 与密钥 |
| 视觉描述 | 默认不运行 | `RAG_ENABLE_VISION=true`、Qwen-VL 与密钥 |
| 文本 PDF | 是 | pdfplumber |
| PDF 页面渲染 | 是（本环境） | 当前可用 `pdftoppm`；代码可回退 pypdfium2 |
| 本地 OCR | 否（本环境） | Tesseract 当前未找到；代码可继续降级或标记人工复核 |

## 8. 已知限制与复现风险

- 当前分支从有大量预先存在修改/删除/未跟踪文件的 `main` 创建；Task 00 自身只新增
  `docs/upgrade/` 下三份文档。提交前必须由仓库所有者确认原有工作区范围。
- `requirements.txt` 只有下限，重新安装可能得到不同大版本组合；上述版本是本次环境快照。
- `load_dotenv()` 和全局 `settings` 在模块导入时生效；更改环境变量后可能需要新进程。
- Vector 检索表面上是读操作，但索引缺失/过期时会自动重建并调用外部 API。
- Streamlit 和 CLI 启动都会准备数据资产；不是纯只读启动。
- 当前评测没有负样本和真实多模态 Golden Case，不能从本次指标推导拒答或多模态质量。
- 安全测试验证了关键边界，但不能替代业务口径正确性、资源限制、超时或并发测试。
