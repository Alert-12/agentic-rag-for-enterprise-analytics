from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.agents.analytics_agent import format_conversation_context, run_analysis
from src.data.prepare_olist_assets import prepare_olist_assets
from src.sql.duckdb_manager import initialize_duckdb


st.set_page_config(
    page_title="Enterprise Analytics Copilot",
    page_icon="📊",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 1100px;
    }
    [data-testid="stToolbar"] {
        display: none;
    }
    [data-testid="stStatusWidget"] {
        display: none;
    }
    .hero-card {
        padding: 1.2rem 1.4rem;
        border: 1px solid rgba(49, 51, 63, 0.14);
        border-radius: 18px;
        background: linear-gradient(135deg, #f6f8ff 0%, #f9fbf5 100%);
        margin-bottom: 1rem;
    }
    .hero-title {
        font-size: 2rem;
        font-weight: 700;
        color: #152238;
        margin-bottom: 0.3rem;
    }
    .hero-subtitle {
        font-size: 1rem;
        color: #425466;
        line-height: 1.5;
    }
    .small-label {
        font-size: 0.82rem;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #5b6b7a;
        margin-bottom: 0.4rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _dedupe_doc_hits(doc_hits: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for item in doc_hits:
        path = item["path"]
        if path in seen:
            continue
        seen.add(path)
        unique.append(item)
    return unique


@st.cache_resource(show_spinner=False)
def bootstrap_project() -> dict:
    prepare_info = prepare_olist_assets()
    registered = initialize_duckdb()
    return {"prepare_info": prepare_info, "registered": registered}


def render_result(result: dict) -> None:
    mode = result.get("mode", "unknown")
    mode_label = {
        "general": "General Response",
        "doc_qa": "RAG Doc QA",
        "sql_analysis": "SQL Analysis",
        "clarification_needed": "Clarification Needed",
        "out_of_scope": "Out Of Scope",
    }.get(mode, mode)

    st.caption(f"Mode: {mode_label}")
    if result.get("route_confidence") is not None:
        st.caption(f"Route confidence: {result['route_confidence']:.2f}")
    if result.get("route_decision_source"):
        st.caption(f"Route decision source: {result['route_decision_source']}")
    if result.get("route_reason"):
        st.caption(f"Route reason: {result['route_reason']}")
    if result.get("next_step"):
        st.caption(f"Next step: {result['next_step']}")

    if result.get("needs_clarification") and result.get("clarification_question"):
        st.info(result["clarification_question"])

    if not result.get("ok", True) and result.get("error_message") and result.get("error_message") != result.get("summary"):
        st.warning(result["error_message"])

    if result.get("chart") and result["chart"].get("path"):
        chart = result["chart"]
        st.subheader(chart.get("title") or "Recommended Chart")
        chart_path = Path(chart["path"])
        if chart_path.exists():
            components.html(chart_path.read_text(encoding="utf-8"), height=560, scrolling=True)
            st.download_button(
                "Download Chart HTML",
                data=chart_path.read_text(encoding="utf-8"),
                file_name=chart_path.name,
                mime="text/html",
                use_container_width=True,
            )
        else:
            st.info(f"Chart file was not found: {chart_path}")

    if result.get("report"):
        report = result["report"]
        st.subheader("Data Report")
        if report.get("content"):
            st.markdown(report["content"])
        report_path = Path(report["path"]) if report.get("path") else None
        if report_path and report_path.exists():
            st.download_button(
                "Download Report Markdown",
                data=report_path.read_text(encoding="utf-8"),
                file_name=report_path.name,
                mime="text/markdown",
                use_container_width=True,
            )

    has_context = any(
        [
            result.get("doc_hits"),
            result.get("schema_hits"),
            result.get("sql"),
            result.get("lint_result") is not None,
            result.get("results_df") is not None,
            result.get("intent_analysis"),
            result.get("sql_error"),
            result.get("sql_repair"),
            result.get("chart_spec"),
            result.get("memory_context"),
            result.get("route_verification"),
        ]
    )
    if not has_context:
        return

    with st.expander("LLM Context", expanded=False):
        if result.get("intent_analysis"):
            st.markdown("**User Intent Analysis**")
            st.write(result["intent_analysis"])

        if result.get("route_verification"):
            st.markdown("**Route Verification**")
            st.write(result["route_verification"])

        if result.get("memory_context"):
            st.markdown("**Memory Context**")
            st.text(result["memory_context"])

        if result.get("doc_hits"):
            unique_doc_hits = _dedupe_doc_hits(result["doc_hits"])
            st.markdown(
                f"**Retrieved Docs**: matched {len(result['doc_hits'])} chunks from {len(unique_doc_hits)} documents"
            )
            for item in unique_doc_hits:
                page = f" · page {item['page_start']}" if item.get("page_start") is not None else ""
                modality = item.get("modality", "text")
                st.markdown(f"- `{Path(item['path']).name}` · {modality}{page}")

        if result.get("schema_hits"):
            st.markdown("**Relevant Schema**")
            for item in result["schema_hits"]:
                st.markdown(f"- `{item['name']}`")

        if result.get("sql"):
            st.markdown("**Generated SQL**")
            st.code(result["sql"], language="sql")

        if result.get("lint_result") is not None:
            lint = result["lint_result"]
            status = "PASS" if lint.get("ok") else "FAIL"
            st.markdown("**SQL Safety Check**")
            st.write(
                {
                    "status": status,
                    "reason": lint.get("reason"),
                    "tables": lint.get("referenced_tables", []),
                }
            )

        if result.get("sql_error"):
            st.markdown("**SQL Execution Error**")
            st.code(result["sql_error"])

        if result.get("sql_repair"):
            st.markdown("**SQL Repair**")
            st.write(result["sql_repair"])

        if result.get("results_df") is not None:
            st.markdown("**Results Preview**")
            df = result["results_df"]
            preview_df = df.head(20)
            st.dataframe(preview_df, use_container_width=True)
            st.caption(f"Rows shown: {len(preview_df)} / total rows: {len(df)}")

        if result.get("chart_spec"):
            st.markdown("**Chart Recommendation**")
            st.write(result["chart_spec"])

        if result.get("chart"):
            st.markdown("**Chart Output**")
            st.write({key: value for key, value in result["chart"].items() if key != "spec"})

        if result.get("report"):
            st.markdown("**Report Output**")
            st.write({"path": result["report"].get("path"), "format": result["report"].get("format")})


st.markdown(
    """
    <div class="hero-card">
        <div class="small-label">RAG + Agent Workflow Demo</div>
        <div class="hero-title">Enterprise Analytics Copilot</div>
        <div class="hero-subtitle">
            A web demo for enterprise knowledge Q&amp;A and natural-language analytics, powered by local RAG retrieval,
            a workflow agent, and DuckDB-backed SQL execution. The app routes each question to <code>general</code>, <code>doc_qa</code>, <code>sql_analysis</code>,
            <code>clarification_needed</code>, or <code>out_of_scope</code>.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Product Overview")
    st.write(
        "This demo simulates an enterprise AI copilot with five routes: `general`, `doc_qa`, `sql_analysis`, `clarification_needed`, and `out_of_scope`."
    )
    st.info("Best for showing how RAG grounding, agent orchestration, and safe Text-to-SQL can work in one product prototype.")
    if st.button("Clear Chat", use_container_width=True):
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "你好，我是 Enterprise Analytics Copilot。你可以问我 KPI 定义、业务规则，或者经营分析问题。",
                "result": None,
            }
        ]
        st.rerun()
    st.subheader("Demo Queries")
    st.markdown(
        "\n".join(
            [
                "- `GMV是什么`",
                "- `Envios 支持上门揽收吗`",
                "- `哪些州贡献最高但评分偏低`",
                "- `不同支付方式的支付金额分布如何`",
                "- `最近增长怎么样`",
                "- `帮我订机票`",
            ]
        )
    )
    st.subheader("What This Shows")
    st.markdown(
        "\n".join(
            [
                "- RAG grounding over a local enterprise knowledge base",
                "- Agent-style workflow orchestration for analytics requests",
                "- Safe SQL generation with whitelist and read-only checks",
                "- DuckDB execution with business summary generation",
                "- Model-recommended charts and downloadable data reports",
            ]
        )
    )
    st.subheader("Demo Dataset")
    st.caption("Olist is used as a public demo dataset to simulate an enterprise analytics copilot scenario.")

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "你好，我是 Enterprise Analytics Copilot。你可以问我 KPI 定义、业务规则，或者经营分析问题。",
            "result": None,
        }
    ]

with st.spinner("Initializing data assets and DuckDB..."):
    bootstrap = bootstrap_project()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("result"):
            render_result(message["result"])

question = st.chat_input("Ask about KPI definitions, business rules, or enterprise analysis...")

if question:
    conversation_context = format_conversation_context(st.session_state.messages)
    st.session_state.messages.append({"role": "user", "content": question, "result": None})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                result = run_analysis(question, conversation_context=conversation_context)
                answer_text = result.get("summary") or result.get("error_message") or "No response generated."
            except Exception as exc:
                result = {
                    "ok": False,
                    "mode": "error",
                    "route_decision_source": None,
                    "route_verification": None,
                    "doc_hits": [],
                    "schema_hits": [],
                    "sql": None,
                    "lint_result": None,
                    "results_df": None,
                    "intent_analysis": {},
                    "next_step": "",
                    "sql_error": None,
                    "sql_repair": None,
                    "memory_context": conversation_context,
                    "chart_spec": None,
                    "chart": None,
                    "report": None,
                    "summary": "请求处理失败，请稍后重试。",
                    "error_code": "UNEXPECTED_ERROR",
                    "error_message": "请求处理失败，请稍后重试。",
                }
                answer_text = result["error_message"]

        st.markdown(answer_text)
        if result.get("mode") != "error":
            render_result(result)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer_text, "result": result if result.get("mode") != "error" else None}
    )
