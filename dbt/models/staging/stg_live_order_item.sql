{{ config(materialized='view') }}

select order_item_id, order_id, menu_item_id, variant_id,
       quantity, unit_price, subtotal
from {{ source('foody_raw', 'LIVE_ORDER_ITEM') }}
