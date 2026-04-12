# KPI Handbook

## What Is KPI

KPI 是 Key Performance Indicator，中文通常译为“关键绩效指标”。
它用于衡量业务目标是否达成，是管理层和分析团队用来跟踪经营表现的核心指标。
在电商分析场景中，GMV、订单数、客单价、评分、退款率都可以作为 KPI。


## GMV

GMV 指订单支付金额总和。当前 MVP 默认使用 `order_payments.payment_value` 汇总，不做退款抵扣。

## Order Count

订单数默认按 `orders.order_id` 去重统计。做成交分析时通常会过滤到 `delivered` 或业务确认的有效状态。

## Average Order Value

客单价定义为 `GMV / 订单数`。如果问题没有特别说明，默认使用已纳入 GMV 口径的订单集合。

## Review Score

评分默认使用 `order_reviews.review_score` 的平均值。一个订单可能存在多条评论记录，需要在 SQL 中明确是否做订单级聚合。

## Delivery Delay Days

延迟天数定义为 `order_delivered_customer_date - order_estimated_delivery_date` 的天数。大于 0 表示晚于承诺时间送达。

## Payment Mix

支付结构通常按 `payment_type` 统计订单数、支付次数或支付金额占比。回答时需要说明采用的是哪种分母。

## High Contribution Definition

“高贡献”不是固定指标，需要在回答或 SQL 中明确采用哪一种口径。当前项目建议优先使用以下 3 种结构化定义：

### Top 5 Groups

按目标贡献指标排序后，取前 5 个州、品类或卖家。  
适合样本量不大、展示型分析、管理层汇报。

### Top 10 Percent

按目标贡献指标排序后，取前 10% 的组别。  
适合更通用的高贡献识别，不依赖固定数量。

### Above Median

将贡献指标高于整体中位数的组别定义为“高贡献”。  
适合做相对分层分析，也适合和“低于平均评分”这类条件组合使用。

### Default Recommendation

如果用户只说“高贡献”但没有明确口径，建议优先采用以下顺序：

1. 地域分析：`Top 5` 或 `Top 10%`
2. 品类/卖家分析：`Top 10%`
3. 做组合筛选时：优先用 `高于中位数` 或 `Top N + 低于整体平均`

在结果总结中应明确说明“高贡献”的具体定义，避免歧义。
