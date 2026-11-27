{{ config(materialized='view') }}

select review_id, aspect, sentiment, score, model_version
from {{ source('foody_raw', 'LIVE_REVIEW_ASPECT') }}
where sentiment in ('positive', 'negative', 'neutral')
