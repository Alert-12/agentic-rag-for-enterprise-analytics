# Orders Data Dictionary

## orders

- `order_id`: 订单唯一标识
- `customer_id`: 客户唯一标识
- `order_status`: 订单状态
- `order_purchase_timestamp`: 下单时间
- `order_approved_at`: 审核通过时间
- `order_delivered_carrier_date`: 交给承运商时间
- `order_delivered_customer_date`: 客户签收时间
- `order_estimated_delivery_date`: 预计送达时间

## order_items

- `order_item_id`: 订单内商品行号
- `product_id`: 商品唯一标识
- `seller_id`: 卖家唯一标识
- `shipping_limit_date`: 最晚发货限制时间
- `price`: 商品价格
- `freight_value`: 运费

## order_payments

- `payment_sequential`: 支付序号
- `payment_type`: 支付方式
- `payment_installments`: 分期数
- `payment_value`: 支付金额

## order_reviews

- `review_id`: 评论唯一标识
- `review_score`: 评分
- `review_comment_title`: 评论标题
- `review_comment_message`: 评论正文
- `review_creation_date`: 评论创建时间
- `review_answer_timestamp`: 评论答复时间
