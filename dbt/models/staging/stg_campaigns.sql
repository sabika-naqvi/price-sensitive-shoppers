select
    c.campaign_id,
    c.household_id,
    d.campaign_type,
    cast(d.start_date as date) as start_date,
    cast(d.end_date as date) as end_date
from {{ source('raw', 'campaigns') }} c
inner join {{ source('raw', 'campaign_descriptions') }} d on c.campaign_id = d.campaign_id
