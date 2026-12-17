-- One row per product, store and week. Code 'A' under display means the normal shelf, so it is
-- not counted as a display.
select
    product_id,
    store_id,
    cast(week as {{ dbt.type_int() }}) as week,
    max({{ flag("mailer_location <> '0'") }}) as in_mailer,
    max({{ flag("display_location not in ('0', 'A')") }}) as on_display
from {{ source('raw', 'promotions') }}
group by 1, 2, 3
