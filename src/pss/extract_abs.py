"""Pull Australian spending and price data from the ABS Data API (no key needed).

If the API cannot be reached, the pipeline uses the dated snapshot in data/abs_snapshot and
says so in the log, so a refresh never fails silently and never invents a number.
"""
from __future__ import annotations

import argparse
import json
import logging
import os

import pandas as pd
import requests

from pss import config

log = logging.getLogger(__name__)

# dataflow / key / first period. Key order for HSI: MEASURE.CATEGORY.PRICE_ADJUSTMENT.TSEST.STATE.FREQ
# Measures: 7 = dollars (millions), 8 = change on previous period, 9 = change through the year.
QUERIES = {
    "hsi_monthly_levels": ("HSI_M", "7..CUR.20.AUS.M", "2023-10"),
    "hsi_monthly_annual_change": ("HSI_M", "9..CUR.20.AUS.M", "2023-10"),
    "hsi_monthly_change": ("HSI_M", "8..CUR.20.AUS.M", "2026-08"),
    "hsi_quarterly_volume": ("HSI_Q", "..CVM.20.AUS.Q", "2026-Q3"),
    "cpi_annual_change": ("CPI", "3.10001+20001.10.50.M", "2025-04"),
}
COLUMNS = ["dataflow", "measure", "category_code", "category_name", "time_period", "obs_value"]


def merge_duplicates(pairs: list[tuple[str, object]]) -> dict:
    """The ABS API can send one series under the same key twice, split across time periods.

    A standard JSON reader keeps only the last copy and silently loses the rest, so repeated keys
    are merged instead.
    """
    out: dict = {}
    for key, value in pairs:
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = merge_duplicates([*out[key].items(), *value.items()])
        else:
            out[key] = value
    return out


def check_complete(df: pd.DataFrame) -> None:
    """Every monthly series must have every month from its first to the latest. Fail, never guess."""
    monthly = df[df.time_period.str.fullmatch(r"\d{4}-\d{2}")]
    for (flow, measure, code), g in monthly.groupby(["dataflow", "measure", "category_code"]):
        months = pd.period_range(g.time_period.min(), monthly[monthly.dataflow == flow].time_period.max(), freq="M")
        missing = sorted(set(map(str, months)) - set(g.time_period))
        if missing:
            raise ValueError(f"{flow} measure {measure} category {code} is missing {len(missing)} months, "
                             f"first {missing[0]}")


def parse_sdmx_json(payload: dict, dataflow: str) -> pd.DataFrame:
    """Flatten SDMX-JSON. Series keys are positions into the dimension lists, so decode by position."""
    data = payload["data"]
    dims = data["structure"]["dimensions"]
    series_dims = dims["series"]
    periods = [v["id"] for v in dims["observation"][0]["values"]]
    ids = [d["id"] for d in series_dims]
    cat_pos = ids.index("CATEGORY") if "CATEGORY" in ids else ids.index("INDEX")
    measure_pos = ids.index("MEASURE")
    rows = []
    for key, series in data["dataSets"][0]["series"].items():
        positions = [int(p) for p in key.split(":")]
        category = series_dims[cat_pos]["values"][positions[cat_pos]]
        measure = series_dims[measure_pos]["values"][positions[measure_pos]]
        for obs, values in series["observations"].items():
            rows.append((dataflow, measure["id"], category["id"], category["name"],
                         periods[int(obs)], float(values[0])))
    return (pd.DataFrame(rows, columns=COLUMNS)
            .sort_values(["measure", "category_code", "time_period"]).reset_index(drop=True))


def fetch(dataflow: str, key: str, start: str) -> pd.DataFrame:
    url = f"{config.ABS_API}/ABS,{dataflow}/{key}"
    response = requests.get(url, params={"startPeriod": start, "format": "jsondata"}, timeout=60)
    response.raise_for_status()
    return parse_sdmx_json(json.loads(response.text, object_pairs_hook=merge_duplicates), dataflow)


def extract(save_snapshot: bool = False) -> str:
    """Write data/raw/abs_observations.parquet. Returns 'api' or 'snapshot'."""
    config.RAW.mkdir(parents=True, exist_ok=True)
    source = "api"
    try:
        if os.getenv("PSS_ABS_SOURCE") == "snapshot":
            raise requests.RequestException("snapshot requested")
        frames = [fetch(*q) for q in QUERIES.values()]
        df = pd.concat(frames, ignore_index=True)
    except requests.RequestException as exc:
        if os.getenv("PSS_ABS_SOURCE") == "api":
            raise
        log.warning("ABS API not used (%s). Using the dated snapshot.", type(exc).__name__)
        df = pd.read_csv(config.ABS_SNAPSHOT / "abs_observations.csv",
                         dtype={"measure": str, "category_code": str})
        source = "snapshot"
    if df.empty or df["obs_value"].isna().any():
        raise ValueError("ABS extract is empty or has missing values")
    check_complete(df)
    if save_snapshot and source == "api":
        df.to_csv(config.ABS_SNAPSHOT / "abs_observations.csv", index=False)
    df["source"] = source
    df.to_parquet(config.RAW / "abs_observations.parquet", index=False)
    log.info("ABS: %s rows from %s, latest month %s", len(df), source,
             df.loc[df.dataflow == "HSI_M", "time_period"].max())
    return source


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--save-snapshot", action="store_true", help="Update the committed snapshot from the API")
    extract(parser.parse_args().save_snapshot)
