import unittest
from unittest.mock import patch

from src.agents.analytics_agent import generate_sql, repair_sql, summarize_results


class AnalyticsPromptTests(unittest.TestCase):
    @patch("src.agents.analytics_agent.render_schema_context")
    @patch("src.agents.analytics_agent.search_docs")
    @patch("src.agents.analytics_agent.simple_chat")
    def test_generate_sql_adds_growth_constraints(self, mock_simple_chat, mock_search_docs, mock_render_schema_context):
        mock_simple_chat.return_value = "select 1"
        mock_search_docs.return_value = []
        mock_render_schema_context.return_value = "Table: fact_order_items"

        generate_sql("2017到2018年销量增长最多的是什么商品")

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("两个年份各自的指标值", prompt)
        self.assertIn("商品类目粒度返回", prompt)

    @patch("src.agents.analytics_agent.render_schema_context")
    @patch("src.agents.analytics_agent.search_docs")
    @patch("src.agents.analytics_agent.simple_chat")
    def test_generate_sql_maps_revenue_word_to_gmv(self, mock_simple_chat, mock_search_docs, mock_render_schema_context):
        mock_simple_chat.return_value = "select 1"
        mock_search_docs.return_value = []
        mock_render_schema_context.return_value = "Table: fact_orders\nColumns: purchase_month, gmv, payment_value_total"

        generate_sql("2017年月度收益增长趋势")

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("收益、营收、收入、销售额", prompt)
        self.assertIn("fact_orders.gmv", prompt)
        self.assertIn("不要生成 revenue", prompt)

    @patch("src.agents.analytics_agent.render_schema_context")
    @patch("src.agents.analytics_agent.search_docs")
    @patch("src.agents.analytics_agent.simple_chat")
    def test_generate_sql_includes_route_intent_context(self, mock_simple_chat, mock_search_docs, mock_render_schema_context):
        mock_simple_chat.return_value = "select 1"
        mock_search_docs.return_value = []
        mock_render_schema_context.return_value = "Table: fact_orders"
        route_context = '{"intent_analysis":{"metrics":["GMV"],"dimensions":["purchase_month"]},"next_step":"生成SQL"}'

        generate_sql("2017年月度收益增长趋势", route_context=route_context)

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("路由与用户意图分析", prompt)
        self.assertIn('"metrics":["GMV"]', prompt)
        self.assertIn('"dimensions":["purchase_month"]', prompt)

    @patch("src.agents.analytics_agent.render_schema_context")
    @patch("src.agents.analytics_agent.simple_chat")
    def test_repair_sql_includes_error_and_schema(self, mock_simple_chat, mock_render_schema_context):
        mock_simple_chat.return_value = "select purchase_month, sum(gmv) as monthly_revenue from fact_orders group by 1"
        mock_render_schema_context.return_value = "Table: fact_orders\nColumns: purchase_month, gmv"

        repaired_sql = repair_sql(
            question="2017年月度收益增长趋势",
            failed_sql="select purchase_month, sum(revenue) from fact_orders group by 1",
            sql_error="Binder Error: Referenced column revenue not found",
        )

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("失败 SQL", prompt)
        self.assertIn("Referenced column revenue not found", prompt)
        self.assertIn("fact_orders.gmv", prompt)
        self.assertIn("sum(gmv)", repaired_sql)

    @patch("src.agents.analytics_agent.simple_chat")
    def test_summarize_results_adds_category_level_guidance(self, mock_simple_chat):
        mock_simple_chat.return_value = "分析口径: 按结果表解释。"

        summarize_results(
            question="2017到2018年销量增长最多的是什么商品",
            sql="select product_category_name, sales_2017, sales_2018, growth_value from t",
            results_markdown="product_category_name  sales_2017  sales_2018  growth_value\ncama_mesa_banho  10  30  20",
        )

        prompt = mock_simple_chat.call_args.args[0]
        self.assertIn("商品类目", prompt)
        self.assertIn("product_category_name", prompt)
        self.assertIn("sales_2017", prompt)
        self.assertIn("sales_2018", prompt)


if __name__ == "__main__":
    unittest.main()
