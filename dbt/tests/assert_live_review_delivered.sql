select r.review_id
from {{ ref('stg_live_review') }} r
left join {{ ref('stg_live_order') }} o on o.order_id = r.order_id
where o.order_id is null
   or o.order_status <> 'DELIVERED'
   or o.restaurant_id <> r.restaurant_id
   or r.rating not between 1 and 5
