select distinct campaign_id, product_id from {{ source('raw', 'coupons') }}
