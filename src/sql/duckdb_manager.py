from __future__ import annotations

from pathlib import Path

import duckdb

from src.config import settings


RAW_TABLES = [
    "orders",
    "order_items",
    "order_payments",
    "order_reviews",
    "customers",
    "products",
    "sellers",
    "category_translation",
]

OPTIONAL_VIEWS = [
    "fact_orders",
    "fact_order_items",
    "fact_payments",
    "fact_reviews",
    "dim_customers",
    "dim_products",
    "dim_sellers",
]

SEMANTIC_TABLES = [
    "fact_orders",
    "fact_order_items",
    "fact_payments",
    "fact_reviews",
    "dim_customers",
    "dim_products",
    "dim_sellers",
]


def get_database_path() -> Path:
    processed_dir = Path(settings.processed_data_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    return processed_dir / "analytics.duckdb"


def get_connection(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(get_database_path()), read_only=read_only)


def initialize_duckdb() -> list[str]:
    conn = get_connection(read_only=False)
    registered: list[str] = []

    raw_dir = Path(settings.processed_data_dir) / "raw_parquet"
    view_dir = Path(settings.processed_data_dir) / "views_parquet"

    for table_name in RAW_TABLES:
        path = raw_dir / f"{table_name}.parquet"
        if path.exists():
            conn.execute(
                f"create or replace view {table_name} as select * from read_parquet('{path.as_posix()}')"
            )
            registered.append(table_name)

    for view_name in OPTIONAL_VIEWS:
        path = view_dir / f"{view_name}.parquet"
        if path.exists():
            conn.execute(
                f"create or replace view {view_name} as select * from read_parquet('{path.as_posix()}')"
            )
            registered.append(view_name)

    conn.close()
    return registered


def list_queryable_objects(*, semantic_only: bool = True) -> list[str]:
    if semantic_only:
        return [*SEMANTIC_TABLES]
    return [*RAW_TABLES, *OPTIONAL_VIEWS]
