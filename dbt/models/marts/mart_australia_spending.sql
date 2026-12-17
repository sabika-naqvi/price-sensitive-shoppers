-- Latest month and latest quarter by spending category, seasonally adjusted.
with obs as (
    select * from {{ ref('stg_abs_observations') }}
),
latest as (
    select dataflow, measure, category_code, max(time_period) as time_period
    from obs where dataflow in ('HSI_M', 'HSI_Q') group by 1, 2, 3
)
select
    o.dataflow,
    case o.measure when '7' then 'dollars_m' when '8' then 'change_on_previous_period_pct'
                   else 'change_through_year_pct' end as measure,
    case when o.dataflow = 'HSI_Q' then 'volume' else 'current_price' end as price_basis,
    o.category_code,
    o.category_name,
    o.time_period,
    o.obs_value
from obs o
inner join latest l
    on o.dataflow = l.dataflow and o.measure = l.measure
    and o.category_code = l.category_code and o.time_period = l.time_period
