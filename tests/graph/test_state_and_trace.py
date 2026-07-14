from __future__ import annotations

import json
import unittest
from decimal import Decimal

import pandas as pd

from src.graph.state import create_initial_state, normalize_conversation
from src.graph.trace import run_traced


class GraphStateTests(unittest.TestCase):
    def test_initial_state_is_json_native(self):
        state = create_initial_state("  GMV 是什么？  ", thread_id="thread-1", run_id="run-1")
        encoded = json.dumps(state, allow_nan=False, ensure_ascii=False)
        self.assertIn("run-1", encoded)
        self.assertNotIn("DataFrame", encoded)

    def test_conversation_is_bounded_and_roles_are_normalized(self):
        turns = [{"role": "bad", "content": "x" * 2_000} for _ in range(20)]
        normalized = normalize_conversation(turns)
        self.assertLessEqual(len(normalized), 8)
        self.assertTrue(all(turn["role"] == "user" for turn in normalized))
        self.assertTrue(all(len(turn["content"]) <= 800 for turn in normalized))

    def test_initial_state_contains_no_runtime_objects(self):
        state = create_initial_state("test")
        self.assertFalse(any(isinstance(value, pd.DataFrame) for value in state.values()))
        self.assertFalse(any(isinstance(value, Decimal) for value in state.values()))

    def test_trace_is_bounded_and_sanitized(self):
        state = create_initial_state("secret prompt body")
        state["trace"] = [{"node": "old"}] * 64
        update = run_traced("test_node", state, lambda: {
            "next_stage": "done",
            "large": "x" * 10_000,
        })
        self.assertEqual(len(update["trace"]), 64)
        self.assertNotIn("secret prompt body", json.dumps(update["trace"]))

    def test_trace_converts_exception_without_storing_exception(self):
        state = create_initial_state("test")

        def fail():
            raise RuntimeError("boom")

        update = run_traced("broken", state, fail)
        json.dumps(update, allow_nan=False)
        self.assertEqual(update["errors"][0]["code"], "GRAPH_NODE_ERROR")
        self.assertNotIn("RuntimeError('boom')", json.dumps(update))


if __name__ == "__main__":
    unittest.main()
