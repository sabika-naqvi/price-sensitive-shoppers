with features as (
    {{ household_features(1, 53) }}
),

coupons as (
    select
        household_id,
        count(*) as campaigns_received,
        sum(redeemed) as campaigns_redeemed
    from {{ ref('int_campaign_redemption') }}
    group by household_id
)

select
    f.*,
    coalesce(c.campaigns_received, 0) as campaigns_received,
    coalesce(c.campaigns_redeemed, 0) as campaigns_redeemed,
    {{ safe_divide('1.0 * c.campaigns_redeemed', 'c.campaigns_received') }} as coupon_redemption_rate
from features f
left join coupons c on f.household_id = c.household_id
