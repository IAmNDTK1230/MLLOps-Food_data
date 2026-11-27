select order_id
from {{ ref('stg_live_order') }}
where total_amount < 0
   or restaurant_id not in ('2642', '1803', '145')
   or (order_status = 'DELIVERED' and delivered_at is null)

union all

select order_id
from {{ ref('stg_live_order_item') }}
where quantity <= 0 or unit_price < 0 or subtotal <> quantity * unit_price
