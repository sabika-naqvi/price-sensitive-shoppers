{#
  Household features for a range of weeks. Used three times: the full year (the published score),
  the first half and the second half (to test whether a score built on one half holds in the other).
#}
{% macro household_features(first_week, last_week) %}

with lines as (
    select * from {{ ref('int_grocery_lines') }}
    where week between {{ first_week }} and {{ last_week }}
),

spend as (
    select
        household_id,
        count(distinct basket_id) as baskets,
        count(distinct week) as active_weeks,
        sum(sales_value) as spend,
        sum(shelf_value) as shelf_value,
        sum(retail_disc) as loyalty_discount,
        {{ safe_divide('sum(case when is_discounted = 1 then sales_value else 0 end)', 'sum(sales_value)') }}
            as discount_spend_share,
        {{ safe_divide('sum(retail_disc)', 'sum(shelf_value)') }} as discount_depth,
        {{ safe_divide("sum(case when is_private_label = 1 then sales_value else 0 end)", 'sum(sales_value)') }}
            as private_label_share,
        {{ safe_divide('sum(sales_value)', 'count(distinct basket_id)') }} as avg_basket_value,
        {{ safe_divide('count(distinct basket_id)', 'count(distinct week)') }} as trips_per_active_week
    from lines
    group by household_id
),

-- Products the household clearly buys: bought in at least 3 different weeks of the window.
repertoire as (
    select household_id, product_id
    from lines
    group by household_id, product_id
    having count(distinct week) >= 3
),

trips as (
    select distinct household_id, store_id, week
    from lines
    where store_id in (select distinct store_id from {{ ref('stg_promotions') }})
),

bought as (
    select distinct household_id, store_id, week, product_id from lines
),

-- One row per chance to buy: a product the household buys, in a store and week it shopped.
chances as (
    select
        t.household_id,
        r.product_id,
        coalesce(p.in_mailer, 0) as in_mailer,
        coalesce(p.on_display, 0) as on_display,
        {{ flag('coalesce(p.in_mailer, 0) = 1 or coalesce(p.on_display, 0) = 1') }} as promoted,
        {{ flag('b.product_id is not null') }} as was_bought
    from trips t
    inner join repertoire r on t.household_id = r.household_id
    left join {{ ref('stg_promotions') }} p
        on p.product_id = r.product_id and p.store_id = t.store_id and p.week = t.week
    left join bought b
        on b.household_id = t.household_id and b.store_id = t.store_id
        and b.week = t.week and b.product_id = r.product_id
),

by_product as (
    select
        household_id,
        product_id,
        count(*) as n_chances,
        sum(was_bought) as n_bought,
        sum(promoted) as n_promoted,
        sum(promoted * was_bought) as n_promoted_bought
    from chances
    group by household_id, product_id
),

-- Bought while promoted, against what the household's own usual rate for that product predicts.
promo as (
    select
        household_id,
        sum(n_promoted) as promo_chances,
        sum(n_promoted_bought) as promo_bought,
        sum(1.0 * n_promoted * n_bought / n_chances) as promo_expected
    from by_product
    where n_promoted > 0 and n_promoted < n_chances
    group by household_id
)

select
    s.household_id,
    s.baskets,
    s.active_weeks,
    s.spend,
    s.shelf_value,
    s.loyalty_discount,
    s.discount_spend_share,
    s.discount_depth,
    s.private_label_share,
    s.avg_basket_value,
    s.trips_per_active_week,
    coalesce(p.promo_chances, 0) as promo_chances,
    coalesce(p.promo_bought, 0) as promo_bought,
    coalesce(p.promo_expected, 0) as promo_expected,
    -- Adding 5 to both sides pulls households with little evidence towards 1 (no response).
    (coalesce(p.promo_bought, 0) + 5.0) / (coalesce(p.promo_expected, 0) + 5.0) as promo_response_index
from spend s
left join promo p on s.household_id = p.household_id

{% endmacro %}
