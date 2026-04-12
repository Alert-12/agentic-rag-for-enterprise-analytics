from __future__ import annotations

import sqlglot
from sqlglot import exp

from src.sql.duckdb_manager import get_connection, list_queryable_objects


FORBIDDEN_SQL_KEYWORDS = {
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "truncate",
    "create",
    "grant",
    "revoke",
    "attach",
    "copy",
}


def lint_sql(sql: str) -> dict:
    lowered = sql.lower()
    if any(keyword in lowered for keyword in FORBIDDEN_SQL_KEYWORDS):
        return {"ok": False, "reason": "Only read-only SQL is allowed."}

    try:
        parsed = sqlglot.parse_one(sql, read="duckdb")
    except Exception as exc:
        return {"ok": False, "reason": f"SQL parse error: {exc}"}

    if parsed is None or parsed.key.upper() != "SELECT":
        return {"ok": False, "reason": "Only SELECT queries are allowed."}

    allowed_tables = set(list_queryable_objects())
    referenced_tables = sorted(
        {
            table.name
            for table in parsed.find_all(exp.Table)
            if table.name and table.name.lower() not in {"read_parquet"}
        }
    )
    forbidden_tables = [table for table in referenced_tables if table not in allowed_tables]
    if forbidden_tables:
        return {
            "ok": False,
            "reason": f"Query references non-whitelisted tables: {', '.join(forbidden_tables)}",
        }

    return {
        "ok": True,
        "reason": "SQL passed sandbox checks.",
        "referenced_tables": referenced_tables,
    }


def run_sql(sql: str):
    lint_result = lint_sql(sql)
    if not lint_result["ok"]:
        raise ValueError(lint_result["reason"])

    conn = get_connection(read_only=True)
    try:
        return conn.execute(sql).fetchdf()
    finally:
        conn.close()
