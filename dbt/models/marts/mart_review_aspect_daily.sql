{{ config(materialized='view') }}

select r.restaurant_id, r.review_date as period_start,
       a.aspect, a.sentiment, a.model_version, count(*) as mention_count
from {{ ref('stg_live_review_aspect') }} a
join {{ ref('stg_live_review') }} r on r.review_id = a.review_id
group by r.restaurant_id, r.review_date, a.aspect, a.sentiment, a.model_version
