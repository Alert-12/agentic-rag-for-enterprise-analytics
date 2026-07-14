import unittest
from unittest.mock import patch

import pandas as pd

from src.agents.analytics_agent import (
    classify_question,
    format_conversation_context,
    generate_sql,
    resolve_follow_up_question,
    safe_classify_question,
)


class ConversationMemoryTests(unittest.TestCase):
    def test_format_conversation_context_keeps_prior_analysis_state(self):
        messages = [
            {"role": "user", "content": "2017年订单量趋势", "result": None},
            {
                "role": "assistant",
                "content": "2017年订单量整体上升。",
                "result": {
                    "mode": "sql_analysis",
                    "summary": "2017年订单量整体上升。",
                    "sql": "select month, order_count from fact_orders",
                    "chart_spec": {"type": "line", "x": "month", "y": "order_count"},
                    "results_df": pd.DataFrame(
                        {"month": ["2017-01", "2017-02"], "order_count": [10, 12]}
                    ),
                },
            },
        ]

        context = format_conversation_context(messages)

        self.assertIn("Assistant route: sql_analysis", context)
        self.assertIn("Generated SQL", context)
        self.assertIn("order_count", context)
        self.assertIn('"type": "line"', context)

    @patch("src.agents.analytics_agent.simple_chat")
    def test_classify_question_prompt_includes_memory_context(self, mock_simple_chat):
        mock_simple_chat.return_value = (
            '{"label":"sql_analysis","confidence":0.9,"needs_clarification":false,"clarification_question":""}'
        )
        context = "Assistant route: sql_analysis\nGenerated SQL: select month, order_count from fact_orders"

        result = classify_question("那2018呢", conversation_context=context)

        prompt = mock_simple_chat.call_args.args[0]
        self.assertEqual(result["label"], "sql_analysis")
        self.assertIn("历史会话上下文", prompt)
        self.assertIn("Generated SQL", prompt)
        self.assertIn("那2018呢", prompt)

    @patch("src.agents.analytics_agent.classify_question")
    def test_safe_classifier_fallback_routes_follow_up_from_memory(self, mock_classify_question):
        mock_classify_question.side_effect = ValueError("bad json")
        context = "Assistant route: sql_analysis\nGenerated SQL: select month, order_count from fact_orders"

        result = safe_classify_question("那2018呢", conversation_context=context)

        self.assertEqual(result["label"], "sql_analysis")
        self.assertFalse(result["needs_clarification"])

    @patch("src.agents.analytics_agent.classify_question")
    def test_safe_classifier_overrides_clarification_for_metric_dimension_follow_up(self, mock_classify_question):
        mock_classify_question.return_value = {
            "label": "clarification_needed",
            "confidence": 0.95,
            "needs_clarification": True,
            "clarification_question": "请问是哪个年份、哪个业务维度？",
        }
        context = (
            "Memory item 1:\nUser question: 2017年月度收益增长趋势\n\n"
            "Memory item 2:\nAssistant route: sql_analysis\n"
            "Assistant summary: 2017年月度收益按 GMV 统计。\n"
            "Generated SQL: select purchase_month, sum(gmv) as monthly_revenue from fact_orders "
            "where strftime('%Y', order_purchase_timestamp) = '2017' group by 1"
        )

        result = safe_classify_question("那个州贡献多", conversation_context=context)

        self.assertEqual(result["label"], "sql_analysis")
        self.assertFalse(result["needs_clarification"])
        self.assertEqual(result["clarification_question"], "")

    def test_resolve_follow_up_question_inherits_year_metric_and_state_dimension(self):
        context = (
            "Memory item 1:\nUser question: 2017年月度收益增长趋势\n\n"
            "Memory item 2:\nAssistant route: sql_analysis\n"
            "Generated SQL: select purchase_month, sum(gmv) as monthly_revenue from fact_orders "
            "where strftime('%Y', order_purchase_timestamp) = '2017' group by 1"
        )

        resolved_question = resolve_follow_up_question("那个州贡献多", context)

        self.assertIn("2017年", resolved_question)
        self.assertIn("GMV/支付金额", resolved_question)
        self.assertIn("customer_state", resolved_question)

    @patch("src.agents.analytics_agent.simple_chat")
    @patch("src.agents.analytics_agent.render_schema_context")
    @patch("src.agents.analytics_agent.search_docs")
    def test_generate_sql_prompt_includes_memory_context(
        self,
        mock_search_docs,
        mock_render_schema_context,
        mock_simple_chat,
    ):
        mock_search_docs.return_value = []
        mock_render_schema_context.return_value = "fact_orders(month, order_count)"
        mock_simple_chat.return_value = "select month, order_count from fact_orders"
        context = "Assistant route: sql_analysis\nGenerated SQL: select month, order_count from fact_orders"

        sql = generate_sql("那2018呢", conversation_context=context)

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("历史会话上下文", prompt)
        self.assertIn("Generated SQL", prompt)
        self.assertEqual(sql, "select month, order_count from fact_orders")

    @patch("src.agents.analytics_agent.simple_chat")
    @patch("src.agents.analytics_agent.render_schema_context")
    @patch("src.agents.analytics_agent.search_docs")
    def test_generate_sql_tells_model_to_inherit_state_follow_up_context(
        self,
        mock_search_docs,
        mock_render_schema_context,
        mock_simple_chat,
    ):
        mock_search_docs.return_value = []
        mock_render_schema_context.return_value = "fact_orders(purchase_month, customer_state, gmv)"
        mock_simple_chat.return_value = (
            "select customer_state, sum(gmv) as gmv from fact_orders "
            "where strftime('%Y', order_purchase_timestamp) = '2017' group by 1 order by 2 desc"
        )
        context = (
            "Assistant route: sql_analysis\n"
            "Generated SQL: select purchase_month, sum(gmv) from fact_orders "
            "where strftime('%Y', order_purchase_timestamp) = '2017' group by 1"
        )

        generate_sql("那个州贡献多", conversation_context=context)

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("当前问题（如为追问，已补全继承口径）", prompt)
        self.assertIn("2017年", prompt)
        self.assertIn("GMV/支付金额", prompt)
        self.assertIn("继承历史上下文里的时间范围和指标口径", prompt)
        self.assertIn("fact_orders.customer_state", prompt)


if __name__ == "__main__":
    unittest.main()
