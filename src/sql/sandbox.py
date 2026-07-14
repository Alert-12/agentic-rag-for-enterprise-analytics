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


def _collect_cte_names(parsed: exp.Expression) -> set[str]:
    return {
        cte.alias_or_name
        for cte in parsed.find_all(exp.CTE)
        if cte.alias_or_name
    }


def _collect_table_functions(parsed: exp.Expression) -> list[str]:
    """Return FROM sources that are functions instead of named tables.

    DuckDB exposes local files, remote services, and extension-backed databases
    through table functions such as read_parquet, read_csv_auto, glob,
    sqlite_scan, and postgres_scan. These sources do not have a normal table
    name in SQLGlot, so they must be rejected before the table whitelist check.
    """
    functions = set()
    for table in parsed.find_all(exp.Table):
        source = table.this
        if table.name or not isinstance(source, exp.Expression):
            continue
        if isinstance(source, exp.Anonymous):
            functions.add(source.name.lower())
        else:
            functions.add(source.sql_name().lower())
    return sorted(functions)


def lint_sql(sql: str) -> dict:
    lowered = sql.lower()
    if any(keyword in lowered for keyword in FORBIDDEN_SQL_KEYWORDS):
        return {"ok": False, "reason": "Only read-only SQL is allowed."}

    try:
        statements = [statement for statement in sqlglot.parse(sql, read="duckdb") if statement is not None]
    except Exception as exc:
        return {"ok": False, "reason": f"SQL parse error: {exc}"}

    if len(statements) != 1:
        return {"ok": False, "reason": "Exactly one SELECT statement is allowed."}

    parsed = statements[0]
    if parsed is None or parsed.key.upper() != "SELECT":
        return {"ok": False, "reason": "Only SELECT queries are allowed."}

    table_functions = _collect_table_functions(parsed)
    if table_functions:
        return {
            "ok": False,
            "reason": (
                "Table functions and external data sources are not allowed: "
                + ", ".join(table_functions)
            ),
        }

    allowed_tables = set(list_queryable_objects())
    cte_names = {name.lower() for name in _collect_cte_names(parsed)}
    referenced_tables = sorted(
        {
            table.name
            for table in parsed.find_all(exp.Table)
            if table.name
            and table.name.lower() not in cte_names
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
