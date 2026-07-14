import unittest
from unittest.mock import patch

from src.agents.analytics_agent import (
    classify_question,
    run_analysis,
    safe_classify_question,
    validate_route_decision,
)


class RouterClassifierTests(unittest.TestCase):
    def test_route_validator_detects_doc_and_sql_boundary_conflict(self):
        result = validate_route_decision(
            "2017年 GMV 月度趋势",
            {
                "label": "doc_qa",
                "confidence": 0.95,
                "needs_clarification": False,
                "clarification_question": "",
            },
        )

        self.assertFalse(result["ok"])
        self.assertIn("analytical_request_routed_to_doc_qa", result["issues"])

    @patch("src.agents.analytics_agent.verify_route_decision")
    @patch("src.agents.analytics_agent.classify_question")
    def test_high_confidence_valid_route_skips_verifier(self, mock_classify, mock_verify):
        mock_classify.return_value = {
            "label": "doc_qa",
            "confidence": 0.93,
            "needs_clarification": False,
            "clarification_question": "",
        }

        result = safe_classify_question("GMV 是什么")

        self.assertEqual(result["label"], "doc_qa")
        self.assertEqual(result["decision_source"], "primary")
        self.assertFalse(result["verification"]["attempted"])
        mock_verify.assert_not_called()

    @patch("src.agents.analytics_agent.verify_route_decision")
    @patch("src.agents.analytics_agent.classify_question")
    def test_low_confidence_route_uses_one_verifier(self, mock_classify, mock_verify):
        mock_classify.return_value = {
            "label": "sql_analysis",
            "confidence": 0.65,
            "needs_clarification": False,
            "clarification_question": "",
        }
        mock_verify.return_value = {
            "label": "sql_analysis",
            "confidence": 0.91,
            "needs_clarification": False,
            "clarification_question": "",
        }

        result = safe_classify_question("各州订单量排名")

        self.assertEqual(result["label"], "sql_analysis")
        self.assertEqual(result["decision_source"], "verifier_agreement")
        self.assertTrue(result["verification"]["attempted"])
        mock_verify.assert_called_once()

    @patch("src.agents.analytics_agent.verify_route_decision")
    @patch("src.agents.analytics_agent.classify_question")
    def test_verifier_corrects_rule_invalid_primary_route(self, mock_classify, mock_verify):
        mock_classify.return_value = {
            "label": "doc_qa",
            "confidence": 0.96,
            "needs_clarification": False,
            "clarification_question": "",
        }
        mock_verify.return_value = {
            "label": "sql_analysis",
            "confidence": 0.92,
            "needs_clarification": False,
            "clarification_question": "",
        }

        result = safe_classify_question("2017年 GMV 月度趋势")

        self.assertEqual(result["label"], "sql_analysis")
        self.assertEqual(result["decision_source"], "verifier_correction")

    @patch("src.agents.analytics_agent.verify_route_decision")
    @patch("src.agents.analytics_agent.classify_question")
    def test_route_disagreement_stops_with_clarification(self, mock_classify, mock_verify):
        mock_classify.return_value = {
            "label": "doc_qa",
            "confidence": 0.70,
            "needs_clarification": False,
            "clarification_question": "",
        }
        mock_verify.return_value = {
            "label": "sql_analysis",
            "confidence": 0.92,
            "needs_clarification": False,
            "clarification_question": "",
        }

        result = safe_classify_question("GMV")

        self.assertEqual(result["label"], "clarification_needed")
        self.assertEqual(result["decision_source"], "clarification_fallback")
        self.assertEqual(result["verification"]["outcome"], "route_conflict")

    @patch("src.agents.analytics_agent.classify_question")
    def test_fallback_routes_gmv_trend_to_sql(self, mock_classify):
        mock_classify.side_effect = ValueError("bad json")

        result = safe_classify_question("2017年 GMV 月度趋势")

        self.assertEqual(result["label"], "sql_analysis")
        self.assertEqual(result["decision_source"], "deterministic_fallback")

    @patch("src.agents.analytics_agent.classify_question")
    def test_fallback_stops_vague_analytics_for_clarification(self, mock_classify):
        mock_classify.side_effect = ValueError("bad json")

        result = safe_classify_question("最近增长怎么样")

        self.assertEqual(result["label"], "clarification_needed")
        self.assertTrue(result["needs_clarification"])

    @patch("src.agents.analytics_agent.simple_chat")
    def test_classify_question_returns_fixed_json_fields(self, mock_simple_chat):
        mock_simple_chat.return_value = (
            '{"label":"doc_qa","confidence":0.91,"needs_clarification":false,"clarification_question":""}'
        )

        result = classify_question("GMV 是什么")

        self.assertEqual(result["label"], "doc_qa")
        self.assertAlmostEqual(result["confidence"], 0.91)
        self.assertFalse(result["needs_clarification"])
        self.assertEqual(result["clarification_question"], "")
        self.assertEqual(result["intent_analysis"]["route_label"], "doc_qa")
        self.assertIn("GMV", result["intent_analysis"]["summary"])
        self.assertEqual(result["next_step"], "检索本地知识库并基于文档回答。")

    @patch("src.agents.analytics_agent.simple_chat")
    def test_classify_question_returns_model_intent_analysis(self, mock_simple_chat):
        mock_simple_chat.return_value = """
        {
          "label":"sql_analysis",
          "confidence":0.94,
          "needs_clarification":false,
          "clarification_question":"",
          "intent_analysis":{
            "summary":"用户想看2017年月度收益趋势",
            "analysis_goal":"生成月度GMV趋势分析",
            "metrics":["GMV"],
            "dimensions":["purchase_month"],
            "time_range":"2017",
            "filters":[],
            "is_follow_up":false,
            "context_used":[]
          },
          "route_reason":"问题包含时间趋势和收益指标，需要查询结构化数据。",
          "next_step":"检索schema并生成只读SQL。"
        }
        """

        result = classify_question("2017年月度收益增长趋势")

        self.assertEqual(result["label"], "sql_analysis")
        self.assertEqual(result["intent_analysis"]["metrics"], ["GMV"])
        self.assertEqual(result["intent_analysis"]["dimensions"], ["purchase_month"])
        self.assertEqual(result["intent_analysis"]["time_range"], "2017")
        self.assertEqual(result["route_reason"], "问题包含时间趋势和收益指标，需要查询结构化数据。")
        self.assertEqual(result["next_step"], "检索schema并生成只读SQL。")

    @patch("src.agents.analytics_agent.classify_question")
    def test_safe_classify_question_uses_fallback_when_classifier_fails(self, mock_classify_question):
        mock_classify_question.side_effect = ValueError("bad json")

        result = safe_classify_question("你是谁")

        self.assertEqual(result["label"], "general")
        self.assertFalse(result["needs_clarification"])

    @patch("src.agents.analytics_agent.safe_classify_question")
    @patch("src.agents.analytics_agent.generate_sql")
    def test_clarification_needed_blocks_sql_generation(self, mock_generate_sql, mock_safe_classify_question):
        mock_safe_classify_question.return_value = {
            "label": "clarification_needed",
            "confidence": 0.88,
            "needs_clarification": True,
            "clarification_question": "你想看哪个指标、按什么维度、以及时间范围是什么？",
        }

        result = run_analysis("最近增长怎么样")

        self.assertEqual(result["mode"], "clarification_needed")
        self.assertTrue(result["needs_clarification"])
        self.assertIn("时间范围", result["summary"])
        mock_generate_sql.assert_not_called()

    @patch("src.agents.analytics_agent.safe_classify_question")
    @patch("src.agents.analytics_agent.search_docs")
    @patch("src.agents.analytics_agent.generate_sql")
    def test_out_of_scope_does_not_enter_retrieval_or_sql(
        self,
        mock_generate_sql,
        mock_search_docs,
        mock_safe_classify_question,
    ):
        mock_safe_classify_question.return_value = {
            "label": "out_of_scope",
            "confidence": 0.93,
            "needs_clarification": False,
            "clarification_question": "",
        }

        result = run_analysis("帮我订机票")

        self.assertEqual(result["mode"], "out_of_scope")
        self.assertFalse(result["ok"])
        mock_search_docs.assert_not_called()
        mock_generate_sql.assert_not_called()


if __name__ == "__main__":
    unittest.main()
