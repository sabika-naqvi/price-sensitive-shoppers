-- The most recent purchase used for any campaign must be at least one day before it started.
select * from {{ ref('mart_campaign_response') }}
where days_since_last_trip is not null and days_since_last_trip < 1
