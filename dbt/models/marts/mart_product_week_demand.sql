-- Units and average price paid by household, for the 500 best-selling products of the second half.
-- Used to test whether the score predicts real sensitivity to price.
with lines as (
    select * from {{ ref('int_grocery_lines') }} where week > {{ var('first_half_last_week') }}
),

ranked as (
    select product_id, sum(quantity) as units,
           row_number() over (order by count(*) desc, product_id) as product_rank
    from lines
    group by product_id
)

select
    l.product_id,
    l.week,
    l.household_id,
    sum(l.quantity) as units,
    sum(l.sales_value + l.coupon_match_disc) as paid_at_loyalty_price
from lines l
inner join ranked r on r.product_id = l.product_id and r.product_rank <= 500
group by 1, 2, 3
