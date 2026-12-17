-- Second half only: chances to buy and purchases by household and channel, with the expected count
-- from the household's own usual rate for each product.
with lines as (
    select * from {{ ref('int_grocery_lines') }} where week > {{ var('first_half_last_week') }}
),
repertoire as (
    select household_id, product_id from lines group by 1, 2 having count(distinct week) >= 3
),
trips as (
    select distinct household_id, store_id, week from lines
    where store_id in (select distinct store_id from {{ ref('stg_promotions') }})
),
bought as (
    select distinct household_id, store_id, week, product_id from lines
),
chances as (
    select
        t.household_id,
        r.product_id,
        case
            when coalesce(p.in_mailer, 0) = 1 and coalesce(p.on_display, 0) = 1 then 'Mailer and display'
            when coalesce(p.in_mailer, 0) = 1 then 'Mailer only'
            when coalesce(p.on_display, 0) = 1 then 'Display only'
            else 'No promotion'
        end as channel,
        {{ flag('b.product_id is not null') }} as was_bought
    from trips t
    inner join repertoire r on t.household_id = r.household_id
    left join {{ ref('stg_promotions') }} p
        on p.product_id = r.product_id and p.store_id = t.store_id and p.week = t.week
    left join bought b
        on b.household_id = t.household_id and b.store_id = t.store_id
        and b.week = t.week and b.product_id = r.product_id
),
base as (
    select household_id, product_id,
           sum(case when channel = 'No promotion' then 1 else 0 end) as base_chances,
           sum(case when channel = 'No promotion' then was_bought else 0 end) as base_bought
    from chances group by 1, 2
),
cells as (
    select household_id, product_id, channel, count(*) as n, sum(was_bought) as bought
    from chances where channel <> 'No promotion' group by 1, 2, 3
)
-- Mantel-Haenszel terms: summing these over any group gives that group's buying-rate ratio.
select
    c.household_id,
    c.channel,
    sum(c.n) as promo_chances,
    sum(c.bought) as promo_bought,
    sum(1.0 * c.bought * b.base_chances / (c.n + b.base_chances)) as mh_numerator,
    sum(1.0 * b.base_bought * c.n / (c.n + b.base_chances)) as mh_denominator
from cells c
inner join base b on b.household_id = c.household_id and b.product_id = c.product_id
where b.base_chances > 0
group by 1, 2
