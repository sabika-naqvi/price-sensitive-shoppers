select 1 as half, f.* from {{ ref('int_features_first_half') }} f
union all
select 2 as half, f.* from {{ ref('int_features_second_half') }} f
