# 统一分析层设计

## 主题表

### 交易主题

- `fct_orders`
- `fct_order_items`
- `fct_payments`
- `fct_refunds`

### 客户主题

- `dim_customers`
- `dim_customer_geo`
- `dim_customer_segment`

### 卖家主题

- `dim_sellers`
- `dim_seller_geo`

### 商品主题

- `dim_products`
- `dim_product_category`

### 时间主题

- `dim_date`

## 核心统一字段

- `order_id`
- `customer_id`
- `seller_id`
- `product_id`
- `event_timestamp`
- `order_purchase_ts`
- `payment_value`
- `price`
- `freight_value`
- `state`
- `city`

## 关键派生指标

- `gmv`
- `net_revenue`
- `aov`
- `payment_success_rate`
- `refund_rate`
- `repurchase_rate`
- `delivery_delay_days`

## Olist 主数据建模建议

- Olist 的 `customer_unique_id` 作为客户统一键候选
- `order_id` 作为订单级分析主键
- `product_id` 和 `seller_id` 用于商品与卖家分析
- 优先围绕订单、商品、支付、评论、地域建立主题分析层

## 安全约束

- 禁止访问原始敏感字段
- 输出层仅暴露分析视图
- 所有 SQL 默认只允许 `SELECT`
