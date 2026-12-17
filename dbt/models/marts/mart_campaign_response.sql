-- Training table for the response model. Every feature uses only days BEFORE the campaign started.
with offers as (
    select * from {{ ref('int_campaign_redemption') }}
),

campaign_size as (
    select campaign_id, count(distinct product_id) as coupon_products
    from {{ ref('stg_campaign_products') }}
    group by campaign_id
),

history as (
    select
        o.household_id,
        o.campaign_id,
        l.basket_id,
        l.transaction_date,
        l.sales_value,
        l.shelf_value,
        l.retail_disc,
        l.coupon_disc,
        l.is_discounted,
        l.is_private_label,
        {{ flag('cp.product_id is not null') }} as is_campaign_product,
        {{ dbt.datediff('l.transaction_date', 'o.start_date', 'day') }} as days_before
    from offers o
    inner join {{ ref('int_grocery_lines') }} l
        on l.household_id = o.household_id and l.transaction_date < o.start_date
    left join {{ ref('stg_campaign_products') }} cp
        on cp.campaign_id = o.campaign_id and cp.product_id = l.product_id
),

behaviour as (
    select
        household_id,
        campaign_id,
        max(days_before) as days_of_history,
        min(days_before) as days_since_last_trip,
        count(distinct basket_id) as prior_baskets,
        sum(sales_value) as prior_spend,
        sum(case when days_before <= 28 then sales_value else 0 end) as spend_last_28_days,
        {{ safe_divide('sum(case when is_discounted = 1 then sales_value else 0 end)', 'sum(sales_value)') }}
            as prior_discount_spend_share,
        {{ safe_divide('sum(retail_disc)', 'sum(shelf_value)') }} as prior_discount_depth,
        {{ safe_divide('sum(case when is_private_label = 1 then sales_value else 0 end)', 'sum(sales_value)') }}
            as prior_private_label_share,
        {{ safe_divide('sum(case when is_campaign_product = 1 then sales_value else 0 end)', 'sum(sales_value)') }}
            as prior_campaign_product_share,
        sum(case when is_campaign_product = 1 then sales_value else 0 end) as prior_campaign_product_spend,
        sum(case when coupon_disc > 0 then 1 else 0 end) as prior_coupon_lines
    from history
    group by household_id, campaign_id
),

-- Redemptions are dated, so earlier behaviour with coupons is known when the campaign starts.
prior_redemptions as (
    select
        o.household_id,
        o.campaign_id,
        count(r.coupon_upc) as prior_redemptions
    from offers o
    left join {{ ref('stg_coupon_redemptions') }} r
        on r.household_id = o.household_id and r.redemption_date < o.start_date
    group by o.household_id, o.campaign_id
),

prior_offers as (
    select
        o.household_id,
        o.campaign_id,
        count(p.campaign_id) as prior_campaigns_received
    from offers o
    left join offers p
        on p.household_id = o.household_id and p.start_date < o.start_date
    group by o.household_id, o.campaign_id
)

select
    o.household_id,
    o.campaign_id,
    o.campaign_type,
    o.start_date,
    o.end_date,
    o.redeemed,
    s.coupon_products,
    coalesce(b.days_of_history, 0) as days_of_history,
    b.days_since_last_trip,
    coalesce(b.prior_baskets, 0) as prior_baskets,
    coalesce(b.prior_spend, 0) as prior_spend,
    {{ safe_divide('7.0 * b.prior_baskets', 'b.days_of_history') }} as prior_baskets_per_week,
    {{ safe_divide('7.0 * b.prior_spend', 'b.days_of_history') }} as prior_spend_per_week,
    coalesce(b.spend_last_28_days, 0) as spend_last_28_days,
    b.prior_discount_spend_share,
    b.prior_discount_depth,
    b.prior_private_label_share,
    b.prior_campaign_product_share,
    coalesce(b.prior_campaign_product_spend, 0) as prior_campaign_product_spend,
    coalesce(b.prior_coupon_lines, 0) as prior_coupon_lines,
    pr.prior_redemptions,
    po.prior_campaigns_received
from offers o
inner join campaign_size s on s.campaign_id = o.campaign_id
left join behaviour b on b.household_id = o.household_id and b.campaign_id = o.campaign_id
left join prior_redemptions pr on pr.household_id = o.household_id and pr.campaign_id = o.campaign_id
left join prior_offers po on po.household_id = o.household_id and po.campaign_id = o.campaign_id
