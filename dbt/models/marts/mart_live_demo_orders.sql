{{ config(materialized='view') }}

select order_id, restaurant_id, order_date, order_status, total_amount,
       created_at, delivered_at, cancelled_at, source,
       case when order_status = 'DELIVERED' then total_amount else 0 end
           as delivered_revenue
from {{ ref('stg_live_order') }}
