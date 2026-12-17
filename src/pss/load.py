"""Load raw Parquet files into the warehouse: DuckDB on a laptop, or Cloud Storage then BigQuery."""
from __future__ import annotations

import argparse
import logging

import duckdb

from pss import config

log = logging.getLogger(__name__)


def raw_tables() -> list[str]:
    return [*config.JOURNEY_FILES, "abs_observations"]


def load_duckdb(tables: list[str] | None = None) -> None:
    con = duckdb.connect(str(config.DUCKDB_PATH))
    con.execute("create schema if not exists raw")
    for table in tables or raw_tables():
        path = config.RAW / f"{table}.parquet"
        con.execute(f"create or replace table raw.{table} as select * from read_parquet('{path}')")
        rows = con.execute(f"select count(*) from raw.{table}").fetchone()[0]
        log.info("duckdb raw.%s: %s rows", table, f"{rows:,}")
    con.close()


def load_bigquery(tables: list[str] | None = None) -> None:
    """Land files in Cloud Storage unchanged, then load them, so every step can be rerun from raw.

    Without GCS_BUCKET the files load straight from disk. That path works in the free BigQuery
    sandbox, which has no Cloud Storage.
    """
    from google.cloud import bigquery, storage

    if not config.GCP_PROJECT:
        raise SystemExit("Set GCP_PROJECT first (see .env.example).")
    bucket = storage.Client(project=config.GCP_PROJECT).bucket(config.GCS_BUCKET) if config.GCS_BUCKET else None
    bq = bigquery.Client(project=config.GCP_PROJECT, location=config.GCP_LOCATION)
    dataset = bigquery.Dataset(f"{config.GCP_PROJECT}.{config.BQ_RAW_DATASET}")
    dataset.location = config.GCP_LOCATION
    bq.create_dataset(dataset, exists_ok=True)
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    for table in tables or raw_tables():
        path = config.RAW / f"{table}.parquet"
        target = f"{config.GCP_PROJECT}.{config.BQ_RAW_DATASET}.{table}"
        if bucket:
            blob = bucket.blob(f"raw/{table}/{table}.parquet")
            blob.upload_from_filename(str(path), timeout=600)
            job = bq.load_table_from_uri(f"gs://{config.GCS_BUCKET}/{blob.name}", target, job_config=job_config)
        else:
            with path.open("rb") as handle:
                job = bq.load_table_from_file(handle, target, job_config=job_config)
        job.result()
        log.info("bigquery %s.%s: %s rows", config.BQ_RAW_DATASET, table, f"{job.output_rows:,}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["duckdb", "bigquery"], default="duckdb")
    parser.add_argument("--tables", nargs="*", help="Load only these raw tables")
    args = parser.parse_args()
    (load_duckdb if args.target == "duckdb" else load_bigquery)(args.tables)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
