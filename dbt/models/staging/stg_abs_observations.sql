select dataflow, measure, category_code, category_name, time_period, obs_value, source
from {{ source('raw', 'abs_observations') }}
