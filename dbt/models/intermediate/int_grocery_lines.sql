-- Supermarket lines only. Fuel and the miscellaneous department (mostly fuel and coupon
-- adjustments) are removed, as are zero-quantity lines, which record coupons and not purchases.
select
    t.household_id,
    t.store_id,
    t.basket_id,
    t.product_id,
    t.week,
    t.transaction_date,
    t.quantity,
    t.sales_value,
    t.retail_disc,
    t.coupon_disc,
    t.coupon_match_disc,
    t.sales_value + t.retail_disc + t.coupon_match_disc as shelf_value,
    {{ flag('t.retail_disc > 0 or t.coupon_disc > 0 or t.coupon_match_disc > 0') }} as is_discounted,
    p.is_private_label,
    p.department,
    p.product_category
from {{ ref('stg_transactions') }} t
inner join {{ ref('stg_products') }} p on t.product_id = p.product_id
where t.quantity > 0
    and t.sales_value + t.retail_disc + t.coupon_match_disc > 0
    and p.department not in ('FUEL', 'MISCELLANEOUS', 'COUPON', 'POSTAL CENTER', 'PHOTO & VIDEO',
                             'CNTRL/STORE SUP', 'UNKNOWN')
