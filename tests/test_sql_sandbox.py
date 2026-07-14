import unittest

from src.sql.sandbox import lint_sql


class SqlSandboxTests(unittest.TestCase):
    def test_lint_sql_rejects_external_table_functions(self):
        unsafe_queries = [
            "select * from read_parquet('/tmp/secret.parquet')",
            "select * from read_csv_auto('/etc/passwd')",
            "select * from glob('/Users/hao/*')",
            "select * from sqlite_scan('/tmp/external.db', 'users')",
            "select * from postgres_scan('host=example.com', 'public', 'users')",
        ]

        for sql in unsafe_queries:
            with self.subTest(sql=sql):
                result = lint_sql(sql)

                self.assertFalse(result["ok"])
                self.assertIn("external data sources", result["reason"])

    def test_lint_sql_allows_cte_names(self):
        sql = """
        WITH category_gmv AS (
            SELECT
                coi.product_category_name_english,
                SUM(coi.item_gmv) AS gmv,
                STRFTIME('%Y', coi.order_purchase_timestamp) AS year
            FROM fact_order_items coi
            GROUP BY 1, 3
        ),
        category_growth AS (
            SELECT
                product_category_name_english,
                MAX(CASE WHEN year = '2018' THEN gmv ELSE 0 END)
                - MAX(CASE WHEN year = '2017' THEN gmv ELSE 0 END) AS growth_rate
            FROM category_gmv
            GROUP BY 1
            HAVING MAX(CASE WHEN year = '2017' THEN gmv ELSE 0 END) > 0
        )
        SELECT product_category_name_english
        FROM category_growth
        ORDER BY growth_rate DESC
        LIMIT 1
        """

        result = lint_sql(sql)

        self.assertTrue(result["ok"])
        self.assertEqual(result["referenced_tables"], ["fact_order_items"])


if __name__ == "__main__":
    unittest.main()
