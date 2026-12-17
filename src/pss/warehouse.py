"""One way to read marts and write results, whichever warehouse is in use."""
from __future__ import annotations

import os

import duckdb
import pandas as pd

from pss import config

KEYS = ["household_id", "half", "campaign_id", "product_id", "week", "channel",
        "category_code", "dataflow", "measure", "time_period"]
TARGET = os.getenv("PSS_TARGET", "duckdb")


def read_mart(table: str) -> pd.DataFrame:
    """Rows come back in a fixed order. Warehouses do not promise one, and clustering and
    resampling would otherwise give slightly different answers on each run."""
    df = _read(table)
    keys = [c for c in KEYS if c in df.columns]
    return df.sort_values(keys).reset_index(drop=True)


def _read(table: str) -> pd.DataFrame:
    if TARGET == "bigquery":
        from google.cloud import bigquery
        client = bigquery.Client(project=config.GCP_PROJECT, location=config.GCP_LOCATION)
        return client.list_rows(f"{config.GCP_PROJECT}.{config.BQ_MART_DATASET}.{table}").to_dataframe()
    with duckdb.connect(str(config.DUCKDB_PATH), read_only=True) as con:
        return con.execute(f"select * from main_marts.{table}").df()


def write_result(df: pd.DataFrame, table: str) -> None:
    """Model outputs go back next to the marts so the dashboard reads from one place."""
    if TARGET == "bigquery":
        from google.cloud import bigquery
        client = bigquery.Client(project=config.GCP_PROJECT, location=config.GCP_LOCATION)
        client.load_table_from_dataframe(
            df, f"{config.GCP_PROJECT}.{config.BQ_MART_DATASET}.{table}",
            job_config=bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE"),
        ).result()
        return
    with duckdb.connect(str(config.DUCKDB_PATH)) as con:
        con.register("frame", df)
        con.execute(f"create or replace table main_marts.{table} as select * from frame")
