from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from src.graph.runner import run_with_runtime


class FakeGraphAgent:
    def run(self, question, **kwargs):
        return {"runtime": "langgraph", "question": question}


class RuntimeSwitchTests(unittest.TestCase):
    def test_default_runtime_remains_legacy(self):
        calls = []

        def legacy(question, conversation_context=None):
            calls.append(question)
            return {"runtime": "legacy"}

        with patch.dict(os.environ, {}, clear=True):
            result = run_with_runtime("q", legacy_runner=legacy)
        self.assertEqual(result["runtime"], "legacy")
        self.assertEqual(calls, ["q"])

    def test_explicit_langgraph_runtime(self):
        result = run_with_runtime("q", runtime="langgraph", graph_agent=FakeGraphAgent())
        self.assertEqual(result["runtime"], "langgraph")

    def test_environment_can_select_langgraph(self):
        with patch.dict(os.environ, {"AGENT_RUNTIME": "langgraph"}):
            result = run_with_runtime("q", graph_agent=FakeGraphAgent())
        self.assertEqual(result["runtime"], "langgraph")

    def test_invalid_runtime_is_rejected(self):
        with self.assertRaises(ValueError):
            run_with_runtime("q", runtime="autonomous")


if __name__ == "__main__":
    unittest.main()
