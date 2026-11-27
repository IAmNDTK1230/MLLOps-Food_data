{{ config(materialized='view') }}

select restaurant_id, review_date as period_start, overall_sentiment,
       count(*) as review_count
from {{ ref('stg_live_review') }}
group by restaurant_id, review_date, overall_sentiment
