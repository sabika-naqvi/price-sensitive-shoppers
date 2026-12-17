-- One row per household and campaign received, with whether it redeemed any coupon from it.
select
    c.household_id,
    c.campaign_id,
    c.campaign_type,
    c.start_date,
    c.end_date,
    max({{ flag('r.household_id is not null') }}) as redeemed,
    min(r.redemption_date) as first_redemption_date
from {{ ref('stg_campaigns') }} c
left join {{ ref('stg_coupon_redemptions') }} r
    on c.household_id = r.household_id and c.campaign_id = r.campaign_id
group by 1, 2, 3, 4, 5
