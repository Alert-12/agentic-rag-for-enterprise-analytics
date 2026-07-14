from __future__ import annotations

import json
import unittest

from src.schemas import SchemaLookupRequest
from src.services import SchemaService


class SchemaServiceTests(unittest.TestCase):
    def test_returns_structured_view_schema(self):
        calls = []

        def retrieve(query, **kwargs):
            calls.append(kwargs)
            return [{
                "name": "fact_orders",
                "layer": "view",
                "description": "Order grain",
                "columns": [{"name": "gmv", "dtype": "DOUBLE"}],
                "business_questions": ["GMV by state"],
            }]

        result = SchemaService(retriever=retrieve).lookup(SchemaLookupRequest("GMV"))

        self.assertTrue(result.ok)
        self.assertEqual(result.objects[0].columns[0].data_type, "DOUBLE")
        self.assertEqual(result.objects[0].business_rules, ["GMV by state"])
        self.assertEqual(calls[0]["allowed_layers"], {"view"})
        json.loads(result.to_json())

    def test_empty_schema_is_success(self):
        result = SchemaService(retriever=lambda *args, **kwargs: []).lookup(SchemaLookupRequest("x"))
        self.assertTrue(result.ok)
        self.assertEqual(result.objects, [])

    def test_invalid_query_is_structured_error(self):
        result = SchemaService(retriever=lambda *args, **kwargs: []).lookup(SchemaLookupRequest("  "))
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "INVALID_QUERY")

    def test_metadata_is_json_serializable(self):
        result = SchemaService(retriever=lambda *args, **kwargs: [{
            "name": "fact_orders",
            "columns": [],
            "row_count": 10,
            "tags": {"orders", "semantic"},
        }]).lookup(SchemaLookupRequest("orders"))
        json.loads(result.to_json())

    def test_retriever_exception_is_not_empty_success(self):
        def fail(*args, **kwargs):
            raise RuntimeError("catalog unavailable")

        result = SchemaService(retriever=fail).lookup(SchemaLookupRequest("orders"))
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "SCHEMA_RETRIEVAL_FAILED")


if __name__ == "__main__":
    unittest.main()
