select
    household_id,
    age as age_band,
    income as income_band,
    case
        when income in ('Under 15K', '15-24K', '25-34K') then '1 Under 35K'
        when income in ('35-49K', '50-74K') then '2 35K to 74K'
        when income in ('75-99K', '100-124K') then '3 75K to 124K'
        else '4 125K and over'
    end as income_group,
    household_size,
    {{ flag("kids_count <> '0'") }} as has_kids,
    kids_count,
    household_comp,
    home_ownership
from {{ source('raw', 'demographics') }}
