select
    product_id,
    manufacturer_id,
    coalesce(department, 'UNKNOWN') as department,
    coalesce(product_category, 'UNKNOWN') as product_category,
    product_type,
    {{ flag("brand = 'Private'") }} as is_private_label
from {{ source('raw', 'products') }}
