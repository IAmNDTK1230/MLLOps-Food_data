{{ config(materialized='view') }}

-- Legacy CSV foundation only. Full canonical enrichment is owned by
-- dbt_foody/foody_analytics; do not invent NLP fields absent from REVIEWS_SOURCE.
with sales_monthly as (
    select * from {{ ref('restaurant_monthly_sales') }}
), reviews_monthly as (
    select * from {{ ref('restaurant_monthly_reviews') }}
)
select
    coalesce(s.period_start, r.period_start) as analysis_month,
    coalesce(s.restaurant_id, r.restaurant_id) as restaurant_id,
    d.restaurant_name,
    'csv_foundation' as data_scope,
    s.period_start is not null as has_sales_period,
    r.period_start is not null as has_review_period,
    s.order_count,
    s.gross_sales,
    s.delivered_count,
    s.delivered_sales,
    s.cancelled_count,
    s.refunded_count,
    s.aov,
    s.cancellation_rate,
    s.refund_rate,
    r.review_count,
    r.rating_count,
    r.average_rating
from sales_monthly s
full outer join reviews_monthly r
    on s.restaurant_id = r.restaurant_id and s.period_start = r.period_start
left join {{ ref('dim_restaurant') }} d
    on d.restaurant_id = coalesce(s.restaurant_id, r.restaurant_id)
