import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.rag.schema_registry import render_schema_context, search_schema
from src.sql.sandbox import lint_sql


class SemanticSqlBoundaryTests(unittest.TestCase):
    def test_lint_sql_rejects_raw_tables_when_semantic_only_boundary_is_enabled(self):
        sql = "select * from products limit 1"

        result = lint_sql(sql)

        self.assertFalse(result["ok"])
        self.assertIn("products", result["reason"])

    def test_search_schema_can_filter_to_view_layer(self):
        catalog = [
            {
                "name": "products",
                "layer": "raw",
                "description": "raw products",
                "business_questions": ["商品结构如何"],
                "columns": [{"name": "product_category_name"}],
            },
            {
                "name": "fact_order_items",
                "layer": "view",
                "description": "view items",
                "business_questions": ["哪些商品类目销量和GMV最高"],
                "columns": [{"name": "product_category_name_english"}],
            },
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            metadata_dir = Path(tmpdir) / "metadata"
            metadata_dir.mkdir(parents=True, exist_ok=True)
            (metadata_dir / "schema_catalog.json").write_text(
                json.dumps(catalog, ensure_ascii=False),
                encoding="utf-8",
            )
            with patch("src.rag.schema_registry.settings.processed_data_dir", tmpdir):
                results = search_schema(
                    "2017到2018年销量增长最多的是什么商品",
                    top_k=3,
                    allowed_layers={"view"},
                    prefer_view_layer=True,
                )
                context = render_schema_context(
                    "2017到2018年销量增长最多的是什么商品",
                    top_k=3,
                    allowed_layers={"view"},
                    prefer_view_layer=True,
                )

        self.assertEqual([item["name"] for item in results], ["fact_order_items"])
        self.assertIn("Table: fact_order_items", context)
        self.assertNotIn("Table: products", context)


if __name__ == "__main__":
    unittest.main()
