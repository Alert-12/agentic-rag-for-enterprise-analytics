from __future__ import annotations

import re

from src.llm.qwen_client import simple_chat
from src.prompts.system_prompts import (
    ANALYTICS_AGENT_SYSTEM_PROMPT,
    DOC_QA_SYSTEM_PROMPT,
    RESULT_SUMMARY_SYSTEM_PROMPT,
)
from src.rag.doc_index import load_documents, naive_retrieve, vector_retrieve
from src.rag.schema_registry import render_schema_context, search_schema as search_schema_items
from src.sql.sandbox import lint_sql as lint_sql_query
from src.sql.sandbox import run_sql as run_sql_query
from src.config import settings


def _clean_sql_response(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```sql\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip().rstrip(";")


def search_docs(query: str, top_k: int = 3) -> list[dict]:
    try:
        return vector_retrieve(query=query, top_k=top_k)
    except Exception:
        documents = load_documents(settings.docs_dir)
        return naive_retrieve(documents, query=query, top_k=top_k)


def search_schema(query: str, top_k: int = 3) -> list[dict]:
    return search_schema_items(query=query, top_k=top_k)


def is_general_question(question: str) -> bool:
    lowered = question.lower().strip()
    general_markers = [
        "你是谁",
        "我是谁",
        "你能做什么",
        "你可以做什么",
        "hello",
        "hi",
        "hey",
        "你好",
        "在吗",
        "你是什么",
    ]
    return any(marker in lowered for marker in general_markers)


def is_doc_question(question: str) -> bool:
    lowered = question.lower()
    doc_markers = [
        "什么是",
        "是什么意思",
        "定义",
        "口径",
        "解释",
        "介绍",
        "区别",
        "kpi",
        "gmv",
        "aov",
        "review score",
        "payment mix",
        "delivery delay",
    ]
    sql_markers = [
        "趋势",
        "多少",
        "top",
        "最高",
        "最低",
        "分布",
        "占比",
        "sql",
        "查询",
        "分析",
    ]
    if any(marker in lowered for marker in doc_markers):
        return not any(marker in lowered for marker in sql_markers)
    return False


def answer_general_question(question: str) -> dict:
    answer = (
        "我是一个面向 Olist 电商数据的分析智能体原型。"
        "我主要支持三类事情：KPI 和业务规则问答、schema/字段检索、以及基于 DuckDB 的只读经营分析查询。"
        "如果你想让我开始工作，可以直接问例如“GMV是什么意思”或“哪些州贡献最高但评分偏低”。"
    )
    return {
        "question": question,
        "answer": answer,
    }


def answer_from_docs(question: str, top_k: int = 3) -> dict:
    doc_hits = search_docs(question, top_k=top_k)
    doc_context = "\n\n".join(
        [f"Document: {item['path']}\nChunk: {item.get('chunk_id', 'n/a')}\n{item['content'][:1200]}" for item in doc_hits]
    )
    prompt = (
        "请根据下面的文档内容回答用户问题。"
        "如果文档能直接给定义，就直接给定义。"
        "如果文档不足，就明确说明不足。\n\n"
        f"问题:\n{question}\n\n"
        f"文档内容:\n{doc_context or 'No matched docs.'}"
    )
    answer = simple_chat(prompt, system_message=DOC_QA_SYSTEM_PROMPT)
    return {
        "question": question,
        "doc_hits": doc_hits,
        "answer": answer,
    }


def generate_sql(question: str) -> str:
    doc_hits = search_docs(question, top_k=2)
    schema_context = render_schema_context(question, top_k=3)
    doc_context = "\n\n".join(
        [f"Document: {item['path']}\n{item['content'][:800]}" for item in doc_hits]
    )
    prompt = (
        "请根据下面的业务问题、文档上下文和 schema 信息生成 DuckDB 可执行的只读 SQL。"
        "只返回 SQL，不要添加解释，不要使用 markdown 代码块。\n\n"
        f"问题:\n{question}\n\n"
        f"文档上下文:\n{doc_context or 'No matched docs.'}\n\n"
        f"Schema 上下文:\n{schema_context}"
    )
    response = simple_chat(prompt, system_message=ANALYTICS_AGENT_SYSTEM_PROMPT) or ""
    return _clean_sql_response(response)


def lint_sql(sql: str) -> dict:
    return lint_sql_query(sql)


def run_sql(sql: str):
    return run_sql_query(sql)


def summarize_results(question: str, sql: str, results_markdown: str) -> str:
    prompt = (
        "请根据业务问题、执行 SQL 和结果表，输出简洁的 business summary。"
        "需要包含：核心发现、业务含义、风险或注意事项。\n\n"
        f"业务问题:\n{question}\n\n"
        f"SQL:\n{sql}\n\n"
        f"结果:\n{results_markdown}"
    )
    return simple_chat(prompt, system_message=RESULT_SUMMARY_SYSTEM_PROMPT)


def run_analysis(question: str, preview_rows: int = 20) -> dict:
    if is_general_question(question):
        general_result = answer_general_question(question)
        return {
            "mode": "general",
            "question": question,
            "doc_hits": [],
            "schema_hits": [],
            "sql": None,
            "lint_result": None,
            "results_df": None,
            "summary": general_result["answer"],
        }

    if is_doc_question(question):
        doc_result = answer_from_docs(question)
        return {
            "mode": "doc_qa",
            "question": question,
            "doc_hits": doc_result["doc_hits"],
            "schema_hits": [],
            "sql": None,
            "lint_result": None,
            "results_df": None,
            "summary": doc_result["answer"],
        }

    doc_hits = search_docs(question, top_k=3)
    schema_hits = search_schema(question, top_k=3)
    sql = generate_sql(question)
    lint_result = lint_sql(sql)
    if not lint_result["ok"]:
        return {
            "mode": "sql_analysis",
            "question": question,
            "doc_hits": doc_hits,
            "schema_hits": schema_hits,
            "sql": sql,
            "lint_result": lint_result,
            "results_df": None,
            "summary": None,
        }

    results_df = run_sql(sql)
    preview_df = results_df.head(preview_rows)
    summary = summarize_results(
        question=question,
        sql=sql,
        results_markdown=preview_df.to_string(index=False),
    )
    return {
        "mode": "sql_analysis",
        "question": question,
        "doc_hits": doc_hits,
        "schema_hits": schema_hits,
        "sql": sql,
        "lint_result": lint_result,
        "results_df": results_df,
        "summary": summary,
    }
