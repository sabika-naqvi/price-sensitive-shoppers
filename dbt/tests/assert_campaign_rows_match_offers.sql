-- Joins must neither drop nor duplicate offers.
select a.n as mart_rows, b.n as raw_rows
from (select count(*) as n from {{ ref('mart_campaign_response') }}) a
cross join (select count(*) as n from {{ source('raw', 'campaigns') }}) b
where a.n <> b.n
