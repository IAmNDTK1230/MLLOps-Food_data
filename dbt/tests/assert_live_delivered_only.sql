select order_id
from {{ ref('mart_live_demo_orders') }}
where (order_status = 'DELIVERED' and delivered_revenue <> total_amount)
   or (order_status <> 'DELIVERED' and delivered_revenue <> 0)
