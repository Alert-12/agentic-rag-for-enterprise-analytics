from __future__ import annotations

import argparse
import json
import sys

from src.graph.legacy_bridge import LegacyBridge
from src.graph.runner import LangGraphAnalyticsAgent


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the native Task 05 LangGraph workflow.")
    parser.add_argument("--question", required=True)
    parser.add_argument("--thread-id")
    parser.add_argument(
        "--stub-route",
        choices=["general", "doc_qa", "sql_analysis", "clarification_needed", "out_of_scope"],
        help="Stub only the router. Static routes avoid model calls; native doc/SQL routes do not.",
    )
    parser.add_argument(
        "--offline-smoke",
        choices=["doc_qa", "sql_analysis"],
        help="Run a deterministic native subgraph smoke without external model or retrieval calls.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    bridge = None
    services = None
    generation = None
    if args.offline_smoke:
        from src.evaluation.native_probe import build_offline_native_dependencies

        services, generation = build_offline_native_dependencies()
        bridge = LegacyBridge(router=lambda question, conversation_context=None: {
            "label": args.offline_smoke,
            "confidence": 1.0,
            "needs_clarification": False,
            "clarification_question": "",
            "decision_source": "offline_native_smoke",
        })
    if args.stub_route:
        bridge = LegacyBridge(router=lambda question, conversation_context=None: {
            "label": args.stub_route,
            "confidence": 1.0,
            "needs_clarification": args.stub_route == "clarification_needed",
            "clarification_question": "请补充指标、维度和时间范围。"
            if args.stub_route == "clarification_needed" else "",
            "decision_source": "cli_stub",
        })
    result = LangGraphAnalyticsAgent(
        bridge=bridge, services=services, generation=generation
    ).run(
        args.question, thread_id=args.thread_id
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
