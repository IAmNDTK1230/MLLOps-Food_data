{{ config(materialized='view') }}

select review_id, order_id, restaurant_id, rating, review_text,
       created_at, overall_sentiment, source,
       to_date(convert_timezone('Asia/Ho_Chi_Minh', created_at)) as review_date
from {{ source('foody_raw', 'LIVE_REVIEW') }}
where source = 'live_web'
