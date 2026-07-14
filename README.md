# Enterprise Analytics Copilot

An AI copilot for enterprise knowledge Q&A and data analysis, powered by `RAG + Agent workflow`.

This project packages the existing Olist demo dataset into a more general enterprise AI application story. The goal is not to build a heavyweight platform, but to show a practical AI copilot that can:

- answer KPI, terminology, and business-rule questions with RAG grounding
- ingest Markdown, PDF, scanned PDF, and image knowledge with page/source metadata
- route analytics requests into a Text-to-SQL workflow
- generate safe read-only SQL, execute it in DuckDB, and summarize results
- recommend a suitable chart and generate a Markdown data report for analytics answers
- ask clarifying questions when the user request is too vague

`Olist` is used here as a public demo dataset that simulates a realistic internal analytics and knowledge-assistant scenario.

## What This Project Demonstrates

This repo is designed for AI application and AI product interviews. It highlights:

- `LLM routing` for request classification
- bounded route verification with deterministic fallback and clarification on conflicts
- multimodal `RAG` for enterprise knowledge grounding
- `Agent workflow` with tool orchestration
- `Text-to-SQL` for analytics tasks
- `SQL safety guardrails` with whitelist and read-only checks
- `Chart recommendation` and report generation for business-readable outputs
- `Streamlit demo` for rapid AI product prototyping

## Core User Flows

### 1. Knowledge Q&A

Use cases:

- `GMV是什么`
- `KPI是什么`
- `Olist Envios 支持上门揽收吗`

Flow:

1. classify the request as `doc_qa`
2. retrieve relevant text, table, PDF-page, or image chunks from the local knowledge base
3. pass retrieved context to the LLM
4. return a grounded answer

### 2. Analytics Agent

Use cases:

- `哪些州贡献最高但评分偏低`
- `不同支付方式的支付金额分布如何`
- `哪些商品类目销量和GMV最高`

Flow:

1. classify the request as `sql_analysis`
2. retrieve schema and relevant business docs
3. generate DuckDB SQL with the LLM
4. run SQL safety checks
5. execute the query in DuckDB
6. recommend a chart type and fields based on the result
7. generate an HTML chart and Markdown data report
8. summarize the results in business language

### 3. Clarification Flow

Use cases:

- `最近增长怎么样`
- `哪些地方表现不好`

Flow:

1. classify the request as `clarification_needed`
2. return a follow-up question instead of forcing SQL generation

This keeps the demo product-oriented instead of blindly answering vague requests.

## System Routes

The app routes user requests into five modes:

- `general`
- `doc_qa`
- `sql_analysis`
- `clarification_needed`
- `out_of_scope`

The router does not retry indefinitely. A high-confidence route that passes
deterministic validation is accepted directly. Low-confidence or rule-invalid
decisions receive one independent verifier pass. Verifier failures fall back to
deterministic routing; unresolved disagreement returns a clarification question
instead of entering document retrieval or SQL execution.

## Architecture

The project keeps a simple three-layer structure.

### Data Layer

- Olist raw CSV files
- processed parquet outputs
- local DuckDB analytics database
- schema metadata catalog

Key outputs:

- `data/processed/analytics.duckdb`
- `data/processed/raw_parquet/`
- `data/processed/views_parquet/`
- `data/processed/metadata/schema_catalog.json`

### Knowledge Layer

- Markdown, text-based PDF, and captioned image knowledge under `knowledge_base/docs/`
- local RAG index files

Key outputs:

- `data/processed/rag/chunks.json`
- `data/processed/rag/doc_chunks.faiss`

Supported knowledge files:

| Format | Ingestion behavior | Preserved metadata |
| --- | --- | --- |
| `.md` | Split by Markdown section, then by semantic text boundaries | source, title, section |
| `.pdf` | Extract native text and tables; render low-text pages for OCR/vision | source, page, bounding box, rendered page path |
| `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff` | Read a sidecar, local OCR, or optional vision description | source, dimensions, image path, extraction method |

For an image such as `sales_chart.png`, add either `sales_chart.caption.txt`
or `sales_chart.ocr.txt` beside it. The sidecar text becomes the searchable
representation while the original image path is retained in retrieval results.
Scanned PDF pages are marked with `requires_ocr` metadata; automatic OCR and
vision-model captioning use a bounded enrichment pipeline:

1. render low-text PDF pages to PNG with Poppler or pypdfium2
2. use local Tesseract when it is installed
3. optionally call Qwen-VL for OCR plus a factual visual description
4. preserve the rendered page and mark unresolved pages for human review

Vision calls are disabled by default to prevent unexpected API costs. Enable them with:

```env
RAG_ENABLE_VISION=true
QWEN_VISION_API_KEY=your_dashscope_api_key
QWEN_VISION_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_VISION_MODEL=qwen-vl-plus
```

The OpenAI-compatible Qwen-VL request uses a Base64 Data URL for local images.
Results are cached by image hash, model, and prompt version under the RAG assets
directory. File size, PDF page count, render DPI, input pixels, and native-text
threshold are configurable in `.env.example`. If OCR and vision are both
unavailable, the page is retained as a searchable placeholder and marked
`requires_human_review`; it is not silently discarded.

Local OCR is optional. Install Tesseract plus the languages configured by
`RAG_OCR_LANGUAGES` to use it. PDF rendering uses Poppler when a working
`pdftoppm` is available and otherwise falls back to `pypdfium2`.

Build or rebuild the FAISS index after adding knowledge files:

```bash
python -m src.rag.build_doc_index
```

The vector retriever also checks the source fingerprint, embedding model,
chunking configuration, ingestion configuration, and index schema version. It
automatically rebuilds a stale index on the next retrieval.

### Retrieval Evaluation

To evaluate retrieval:

```bash
python -m src.rag.evaluate_retrieval \
  --dataset tests/rag_eval_questions.json \
  --mode both \
  --top-k 3 \
  --output data/processed/rag/evaluation/latest_eval.json
```

Multimodal datasets can specify `expected_sources`, `expected_pages`,
`expected_modalities`, `expected_block_types`, and `should_retrieve`. An example
schema is available at `tests/rag_multimodal_eval_questions.example.json`. Pass
`--min-score` to measure abstention accuracy on unsupported questions.

Reported metrics include document/page/modality/block-type `Hit@1` and `Hit@K`,
MRR, and abstention accuracy. The current 27-question text baseline reaches
`88.89% document Hit@1`, `96.30% document Hit@3`, and `91.98% MRR` with the
embedding + FAISS retriever. Page and modality metrics become meaningful after
real PDF/image cases are added to the evaluation dataset.

### Agent Layer

The agent is implemented as an `LLM based workflow agent with tool orchestration`.

Main actions:

- understand user intent
- choose doc retrieval or analytics workflow
- retrieve documents and schema
- generate safe read-only SQL
- execute queries
- recommend charts and generate analysis reports
- summarize results
- ask for clarification when needed

## Tech Stack

- Python
- Streamlit
- DuckDB
- OpenAI-compatible Qwen API
- FAISS
- Pandas
- SQLGlot

## Demo Entry Points

### Web Demo

```bash
cd /Users/hao/Desktop/RAGAgent
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m streamlit run app.py
```

### CLI Demo

```bash
cd /Users/hao/Desktop/RAGAgent
source .venv/bin/activate
python3 run_agent.py
```

## Environment Setup

Copy `.env.example` to `.env` and configure at least:

```env
QWEN_API_KEY=your_dashscope_api_key
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL=qwen-plus
QWEN_EMBEDDING_API_KEY=your_dashscope_embedding_key
QWEN_EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_BATCH_SIZE=8
QWEN_VISION_API_KEY=your_dashscope_api_key
QWEN_VISION_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_VISION_MODEL=qwen-vl-plus
QWEN_ENABLE_THINKING=false
QWEN_TIMEOUT_SECONDS=60
OLIST_DATA_DIR=./data
PROCESSED_DATA_DIR=./data/processed
DOCS_DIR=./knowledge_base/docs
RAG_INDEX_DIR=./data/processed/rag
RAG_ASSETS_DIR=./data/processed/rag/assets
RAG_CHUNK_SIZE=800
RAG_CHUNK_OVERLAP=120
RAG_ENABLE_VISION=false
RAG_PDF_RENDER_DPI=144
RAG_PDF_TEXT_THRESHOLD=40
RAG_MAX_PDF_PAGES=100
RAG_MAX_IMAGE_BYTES=20971520
RAG_VISION_MAX_PIXELS=2621440
RAG_OCR_LANGUAGES=chi_sim+eng
```

`QWEN_VISION_API_KEY` can be omitted when it is the same as `QWEN_API_KEY`.

## Tests

Run the complete test suite without making paid model calls:

```bash
python -m unittest discover -s tests -v
```

The tests cover route verification and fallback, SQL sandboxing and repair,
conversation memory, multimodal ingestion, OCR/vision caching and fallback, PDF
page rendering, retrieval metrics, and generated analysis artifacts.

## Current Limitations

- Tesseract is a system dependency and is not installed by `requirements.txt`.
- Qwen-VL enrichment is opt-in because it can add latency and API cost.
- OCR and visual descriptions should be sampled for human review before using
  them in high-stakes workflows.
- The bundled baseline is primarily text-based; production-quality multimodal
  evaluation requires representative PDF/image questions and negative cases.

## Suggested Demo Questions

Recommended questions for interviews and demos:

- `GMV是什么`
- `KPI是什么`
- `Olist 是什么公司`
- `Envios 支持上门揽收吗`
- `哪些州贡献最高但评分偏低`
- `不同支付方式的支付金额分布如何`
- `最近增长怎么样`
- `帮我订机票`

These cover:

- RAG document QA
- analytics agent workflow
- clarification handling
- out-of-scope rejection

## Why This Works Well As a Resume Project

This project is intentionally scoped as an AI application demo rather than a heavy infra system.

It is a good resume artifact because it shows:

- product framing for a realistic enterprise use case
- practical use of modern LLM patterns
- understanding of RAG and agent workflows
- awareness of AI safety and grounding
- the ability to turn a technical system into a clear, demoable product

## Resume Bullet Drafts

- Designed and built an `Enterprise Analytics Copilot` using `RAG + Agent workflow`, supporting enterprise knowledge Q&A, business-rule retrieval, and natural-language analytics.
- Implemented an LLM-driven workflow that routes user requests into document QA, Text-to-SQL analysis, clarification, or refusal paths, improving controllability and product UX.
- Built a safe analytics chain with schema retrieval, read-only SQL generation, SQL guardrails, DuckDB execution, and business-summary generation in a Streamlit demo.
- Used a public ecommerce dataset and private-style knowledge documents to simulate a realistic internal AI copilot scenario for enterprise analytics.

## Demo and Interview Materials

Useful supporting docs:

- [Demo Script](/Users/hao/Desktop/RAGAgent/docs/demo_script.md)
- [Resume Project Brief](/Users/hao/Desktop/RAGAgent/docs/resume_project_brief.md)
- [Interview QA](/Users/hao/Desktop/RAGAgent/docs/interview_qa.md)

## Current Scope

This version is intentionally focused on:

- clear AI product storytelling
- stable demo flows
- RAG + Agent workflow explanation
- interview-ready presentation

It does not try to be:

- a production-grade multi-agent platform
- a large-scale retrieval infra project
- a full enterprise permission or observability system
