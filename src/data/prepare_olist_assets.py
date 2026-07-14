from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from src.config import settings


RAW_TABLE_FILES = {
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

OPTIONAL_VIEW_FILES = {
    "fact_orders": "fact_orders.parquet",
    "fact_order_items": "fact_order_items.parquet",
    "fact_payments": "fact_payments.parquet",
    "fact_reviews": "fact_reviews.parquet",
    "dim_customers": "dim_customers.parquet",
    "dim_products": "dim_products.parquet",
    "dim_sellers": "dim_sellers.parquet",
}

DATETIME_COLUMNS = {
    "orders": [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
    "order_items": ["shipping_limit_date"],
    "order_reviews": ["review_creation_date", "review_answer_timestamp"],
}


def read_olist_tables(raw_dir: str | Path | None = None) -> dict[str, pd.DataFrame]:
    base_dir = Path(raw_dir or settings.olist_data_dir)
    tables: dict[str, pd.DataFrame] = {}
    for table_name, file_name in RAW_TABLE_FILES.items():
        path = base_dir / file_name
        if not path.exists():
            raise FileNotFoundError(f"Missing expected Olist file: {path}")
        tables[table_name] = pd.read_csv(path)

    for table_name, columns in DATETIME_COLUMNS.items():
        for column in columns:
            if column in tables[table_name].columns:
                tables[table_name][column] = pd.to_datetime(
                    tables[table_name][column],
                    errors="coerce",
                )
    return tables


def build_optional_views(raw_tables: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    customers = raw_tables["customers"].copy()
    products = raw_tables["products"].copy().merge(
        raw_tables["category_translation"],
        how="left",
        on="product_category_name",
    )
    sellers = raw_tables["sellers"].copy()
    orders = raw_tables["orders"].copy()
    order_items = raw_tables["order_items"].copy()
    order_payments = raw_tables["order_payments"].copy()
    order_reviews = raw_tables["order_reviews"].copy()

    payment_summary = (
        order_payments.groupby("order_id", as_index=False)
        .agg(
            payment_value_total=("payment_value", "sum"),
            payment_installments_max=("payment_installments", "max"),
            payment_type_primary=("payment_type", "first"),
        )
    )
    review_summary = (
        order_reviews.groupby("order_id", as_index=False)
        .agg(
            review_score_mean=("review_score", "mean"),
            review_count=("review_id", "count"),
        )
    )

    fact_orders = (
        orders.merge(customers, how="left", on="customer_id")
        .merge(payment_summary, how="left", on="order_id")
        .merge(review_summary, how="left", on="order_id")
    )
    fact_orders["purchase_month"] = (
        fact_orders["order_purchase_timestamp"].dt.to_period("M").astype("string")
    )
    fact_orders["delivery_days"] = (
        fact_orders["order_delivered_customer_date"]
        - fact_orders["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400
    fact_orders["delivery_delay_days"] = (
        fact_orders["order_delivered_customer_date"]
        - fact_orders["order_estimated_delivery_date"]
    ).dt.total_seconds() / 86400
    fact_orders["is_delayed"] = fact_orders["delivery_delay_days"].gt(0)
    fact_orders["gmv"] = fact_orders["payment_value_total"].fillna(0.0)

    fact_order_items = (
        order_items.merge(
            fact_orders[
                [
                    "order_id",
                    "customer_id",
                    "order_status",
                    "order_purchase_timestamp",
                    "purchase_month",
                    "customer_state",
                    "review_score_mean",
                    "delivery_days",
                    "delivery_delay_days",
                    "is_delayed",
                ]
            ],
            how="left",
            on="order_id",
        )
        .merge(products, how="left", on="product_id")
        .merge(sellers, how="left", on="seller_id", suffixes=("", "_seller"))
    )
    fact_order_items["item_gmv"] = (
        fact_order_items["price"].fillna(0.0)
        + fact_order_items["freight_value"].fillna(0.0)
    )

    fact_payments = order_payments.merge(
        orders[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]],
        how="left",
        on="order_id",
    )
    fact_reviews = order_reviews.merge(
        orders[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]],
        how="left",
        on="order_id",
    )
    dim_customers = customers.copy()
    dim_products = products.copy()
    dim_sellers = sellers.copy()

    return {
        "fact_orders": fact_orders,
        "fact_order_items": fact_order_items,
        "fact_payments": fact_payments,
        "fact_reviews": fact_reviews,
        "dim_customers": dim_customers,
        "dim_products": dim_products,
        "dim_sellers": dim_sellers,
    }


def _table_description(table_name: str) -> str:
    descriptions = {
        "orders": "Olist 原始订单表，按 order_id 粒度记录订单生命周期时间戳与状态。",
        "order_items": "Olist 原始订单商品明细表，按 order_id + order_item_id 粒度记录成交商品、卖家与金额。",
        "order_payments": "Olist 原始支付表，按支付记录粒度记录支付方式、分期和支付金额。",
        "order_reviews": "Olist 原始评论表，按 review_id 粒度记录评论分数和评论时间。",
        "customers": "Olist 原始客户表，记录 customer_id 与客户城市、州、邮编前缀。",
        "products": "Olist 原始商品表，记录商品类目、尺寸、重量等属性。",
        "sellers": "Olist 原始卖家表，记录卖家城市、州和邮编前缀。",
        "category_translation": "商品类目翻译表，将葡语类目翻译成英语类目名。",
        "fact_orders": "规范化订单事实视图，整合订单、客户、支付和评论摘要。",
        "fact_order_items": "规范化订单商品事实视图，整合订单、商品和卖家信息。",
        "fact_payments": "规范化支付事实视图，方便分析支付方式与金额分布。",
        "fact_reviews": "规范化评论事实视图，方便分析评分与订单表现。",
        "dim_customers": "客户维表，基于原始 customers 表直接暴露。",
        "dim_products": "商品维表，整合类目翻译信息。",
        "dim_sellers": "卖家维表，基于原始 sellers 表直接暴露。",
    }
    return descriptions[table_name]


def _business_questions(table_name: str) -> list[str]:
    mapping = {
        "orders": ["订单状态分布如何", "订单时间范围是什么"],
        "order_items": ["哪些商品类目卖得最好", "卖家贡献如何"],
        "order_payments": ["支付方式分布如何", "分期对客单价是否有影响"],
        "order_reviews": ["评分分布如何", "低评分订单有什么特征"],
        "customers": ["订单来自哪些州", "客户地域分布如何"],
        "products": ["核心品类有哪些", "高客单商品有什么特点"],
        "sellers": ["卖家集中在哪些地区", "核心卖家贡献如何"],
        "category_translation": ["葡语类目如何映射到英语类目"],
        "fact_orders": ["最近30天订单数和GMV趋势如何", "哪些州贡献最高但评分偏低"],
        "fact_order_items": ["哪些品类销量和GMV最高", "哪些卖家表现最好"],
        "fact_payments": ["支付方式和客单价关系如何"],
        "fact_reviews": ["延迟交付是否影响评分"],
        "dim_customers": ["客户地区分布如何"],
        "dim_products": ["不同类目商品结构如何"],
        "dim_sellers": ["卖家地域分布如何"],
    }
    return mapping[table_name]


def _write_parquet_tables(tables: dict[str, pd.DataFrame], base_dir: Path) -> None:
    base_dir.mkdir(parents=True, exist_ok=True)
    for table_name, df in tables.items():
        output_path = base_dir / f"{table_name}.parquet"
        temp_path = base_dir / f".{table_name}.{os.getpid()}.tmp.parquet"
        df.to_parquet(temp_path, index=False)
        temp_path.replace(output_path)


def _build_schema_catalog(
    raw_tables: dict[str, pd.DataFrame],
    optional_views: dict[str, pd.DataFrame],
) -> list[dict]:
    catalog = []
    for layer, tables in (("raw", raw_tables), ("view", optional_views)):
        for table_name, df in tables.items():
            catalog.append(
                {
                    "name": table_name,
                    "layer": layer,
                    "description": _table_description(table_name),
                    "row_count": int(len(df)),
                    "columns": [
                        {"name": column, "dtype": str(dtype)}
                        for column, dtype in df.dtypes.items()
                    ],
                    "business_questions": _business_questions(table_name),
                }
            )
    return catalog


def _write_metadata(catalog: list[dict], metadata_dir: Path) -> Path:
    metadata_dir.mkdir(parents=True, exist_ok=True)
    output_path = metadata_dir / "schema_catalog.json"
    output_path.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path


def prepare_olist_assets() -> dict[str, list[str]]:
    raw_tables = read_olist_tables()
    optional_views = build_optional_views(raw_tables)

    processed_dir = Path(settings.processed_data_dir)
    raw_dir = processed_dir / "raw_parquet"
    views_dir = processed_dir / "views_parquet"
    metadata_dir = processed_dir / "metadata"

    _write_parquet_tables(raw_tables, raw_dir)
    _write_parquet_tables(optional_views, views_dir)
    catalog = _build_schema_catalog(raw_tables, optional_views)
    _write_metadata(catalog, metadata_dir)

    return {
        "raw_tables": sorted(raw_tables),
        "views": sorted(optional_views),
        "metadata_files": ["schema_catalog.json"],
    }


if __name__ == "__main__":
    result = prepare_olist_assets()
    print(json.dumps(result, ensure_ascii=False, indent=2))
