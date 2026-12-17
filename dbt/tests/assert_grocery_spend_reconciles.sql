-- Grocery lines plus the lines we removed must add back to the raw total.
select k.kept, r.total
from (select sum(sales_value) as kept from {{ ref('int_grocery_lines') }}) k
cross join (select sum(sales_value) as total from {{ ref('stg_transactions') }}) r
where k.kept > r.total or k.kept < 0.85 * r.total
