{{ config(materialized='view') }}

select order_id, restaurant_id, created_at, updated_at, delivered_at,
       cancelled_at, total_amount, order_status, source,
       to_date(convert_timezone('Asia/Ho_Chi_Minh', created_at)) as order_date
from {{ source('foody_raw', 'LIVE_ORDER') }}
where source = 'live_web'
