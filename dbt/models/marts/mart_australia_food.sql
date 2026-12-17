-- Food spending growth next to food price growth, by month.
with levels as (
    select category_code, time_period, obs_value,
           lag(obs_value, 12) over (partition by category_code order by time_period) as year_ago
    from {{ ref('stg_abs_observations') }}
    where dataflow = 'HSI_M' and measure = '7'
),
growth as (
    select time_period,
           max(case when category_code = '10' then obs_value end) as food_spending_m,
           max(case when category_code = '10' then 100.0 * (obs_value / year_ago - 1) end) as food_spending_growth_pct,
           max(case when category_code = '60' then 100.0 * (obs_value / year_ago - 1) end) as eating_out_growth_pct,
           max(case when category_code = 'TOT' then 100.0 * (obs_value / year_ago - 1) end) as total_spending_growth_pct
    from levels group by time_period
),
prices as (
    select time_period,
           max(case when category_code = '20001' then obs_value end) as food_price_growth_pct,
           max(case when category_code = '10001' then obs_value end) as all_price_growth_pct
    from {{ ref('stg_abs_observations') }}
    where dataflow = 'CPI' group by time_period
)
select g.*, p.food_price_growth_pct, p.all_price_growth_pct
from growth g
left join prices p on p.time_period = g.time_period
