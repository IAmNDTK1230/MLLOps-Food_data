{{ config(materialized='view') }}

with historical as (
    select restaurant_id, period_start,
           order_count, delivered_count, delivered_sales,
           cancelled_count, 'historical' as data_scope
    from {{ ref('restaurant_daily_sales') }}
), live as (
    select restaurant_id, order_date as period_start,
           count(*) as order_count,
           sum(case when order_status = 'DELIVERED' then 1 else 0 end) as delivered_count,
           sum(delivered_revenue) as delivered_sales,
           sum(case when order_status = 'CANCELLED' then 1 else 0 end) as cancelled_count,
           'live_web' as data_scope
    from {{ ref('mart_live_demo_orders') }}
    group by restaurant_id, order_date
)
select * from historical
union all
select * from live
