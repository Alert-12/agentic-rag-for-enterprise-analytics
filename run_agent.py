from src.agents.analytics_agent import run_analysis
from src.data.prepare_olist_assets import prepare_olist_assets
from src.sql.duckdb_manager import initialize_duckdb


def _print_section(title: str) -> None:
    print(f"\n{'=' * 20}{title}{'=' * 20}")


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


def main() -> None:
    question = input("你好，可以问我任何问题: ").strip()
    if not question:
        raise ValueError("问题不能为空。")

    prepare_olist_assets()
    initialize_duckdb()
    result = run_analysis(question)

    mode = result.get("mode", "unknown")
    mode_label = {
        "general": "General Response",
        "doc_qa": "RAG Doc QA",
        "sql_analysis": "SQL Analysis",
    }.get(mode, mode)
    _print_section("Mode")
    print(mode_label)

    if result["doc_hits"]:
        unique_doc_hits = _dedupe_doc_hits(result["doc_hits"])
        _print_section("Retrieved Docs")
        print(f"Matched {len(result['doc_hits'])} chunks from {len(unique_doc_hits)} documents")
        for item in unique_doc_hits:
            print(f"- {item['path']}")

    if result["schema_hits"]:
        _print_section("Relevant Schema")
        for item in result["schema_hits"]:
            print(f"- {item['name']}")

    if result["sql"]:
        _print_section("Generated SQL")
        print(result["sql"] or "No SQL generated.")

    if result["lint_result"] is not None:
        _print_section("SQL Safety Check")
        lint = result["lint_result"]
        print(f"status: {'PASS' if lint.get('ok') else 'FAIL'}")
        print(f"reason: {lint.get('reason')}")
        if lint.get("referenced_tables"):
            print(f"tables: {', '.join(lint['referenced_tables'])}")

    if result["results_df"] is not None:
        _print_section("Results Preview")
        print(result["results_df"].head(20).to_string(index=False))

    if result["summary"]:
        title = "Answer" if result.get("mode") in {"doc_qa", "general"} else "Business Summary"
        _print_section(title)
        print(result["summary"])


if __name__ == "__main__":
    main()
