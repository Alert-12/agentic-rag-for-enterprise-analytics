# Data Directory

这个目录存放项目使用的原始 Olist 数据文件。

## 当前内容

- `olist_orders_dataset.csv`
- `olist_order_items_dataset.csv`
- `olist_order_payments_dataset.csv`
- `olist_order_reviews_dataset.csv`
- `olist_customers_dataset.csv`
- `olist_products_dataset.csv`
- `olist_sellers_dataset.csv`
- `product_category_name_translation.csv`

## 说明

- `data/processed/` 下的产物是运行时自动生成的，不建议提交到 GitHub。
- 如果你替换原始数据，重新运行项目时会自动重建处理后的 parquet、metadata 和 DuckDB 文件。
