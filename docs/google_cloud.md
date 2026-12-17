# Running on Google Cloud

The default build uses DuckDB, so anyone can reproduce the results for free. The same dbt models also target BigQuery.

> **Status:** the DuckDB build is run and tested end to end. The BigQuery SQL is checked for valid syntax in `tests/test_sql_for_bigquery.py`. Update this note once the first BigQuery run is complete.

## Option A: free sandbox (no billing)

The sandbox has no Cloud Storage, so files load straight from disk. Tables expire after 60 days.

1. Create a project at [console.cloud.google.com](https://console.cloud.google.com) and open BigQuery.
2. Sign in from the terminal: `gcloud auth application-default login`
3. Copy `.env.example` to `.env`, set `GCP_PROJECT` and leave `GCS_BUCKET` empty.
4. Run:

```bash
pip install -r requirements-gcp.txt
set -a && source .env && set +a
make bigquery
```

## Option B: Cloud Storage landing zone

1. **Set a budget alert first** (Billing, then Budgets and alerts). A small monthly limit with alerts at 50% and 90% is enough for this project.
2. Turn on billing and create a bucket in the same region as the dataset:
   `gcloud storage buckets create gs://YOUR-BUCKET --location=australia-southeast1 --uniform-bucket-level-access`
3. Set `GCS_BUCKET` in `.env` and run `make bigquery`.

Raw files land in Cloud Storage unchanged, then load into `pss_raw`. dbt builds `pss_staging`, `pss_intermediate` and `pss_marts`. `profiles.yml` caps each query at 20 GB billed.
