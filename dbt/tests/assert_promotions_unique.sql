select product_id, store_id, week from {{ ref('stg_promotions') }}
group by 1, 2, 3 having count(*) > 1
