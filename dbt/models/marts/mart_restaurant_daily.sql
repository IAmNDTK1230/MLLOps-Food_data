{{ config(materialized='view') }}

with review_counts as (
    select restaurant_id, period_start, sum(review_count) as review_count
    from {{ ref('mart_review_sentiment_daily') }}
    group by restaurant_id, period_start
)
select s.restaurant_id, s.period_start, s.data_scope,
       s.order_count, s.delivered_count, s.delivered_sales, s.cancelled_count,
       coalesce(r.review_count, 0) as live_review_count
from {{ ref('mart_sales_daily') }} s
left join review_counts r on r.restaurant_id = s.restaurant_id
    and r.period_start = s.period_start and s.data_scope = 'live_web'
