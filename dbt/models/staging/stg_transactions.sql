-- Timestamps are stored in UTC; subtracting 5 hours returns them to US Eastern standard time.
select
    household_id,
    store_id,
    basket_id,
    product_id,
    cast(week as {{ dbt.type_int() }}) as week,
    cast({{ dbt.dateadd('hour', -5, 'transaction_timestamp') }} as date) as transaction_date,
    quantity,
    sales_value,
    retail_disc,
    coupon_disc,
    coupon_match_disc
from {{ source('raw', 'transactions') }}
