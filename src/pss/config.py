"""Paths and settings. Secrets and project ids come from the environment, never from code."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
ABS_SNAPSHOT = ROOT / "data" / "abs_snapshot"
RESULTS = ROOT / "reports" / "results"
FIGURES = ROOT / "reports" / "figures"
DUCKDB_PATH = Path(os.getenv("PSS_DUCKDB_PATH", ROOT / "data" / "warehouse.duckdb"))

# The Complete Journey, pinned to one commit so every run uses identical files.
JOURNEY_COMMIT = "5b5d06192b9856edd04e4d405787af2f2e4a1fef"
JOURNEY_BASE = f"https://raw.githubusercontent.com/bradleyboehmke/completejourney/{JOURNEY_COMMIT}/data"
JOURNEY_FILES = {
    "transactions": "transactions.rds",
    "promotions": "promotions.rds",
    "products": "products.rda",
    "demographics": "demographics.rda",
    "campaigns": "campaigns.rda",
    "campaign_descriptions": "campaign_descriptions.rda",
    "coupons": "coupons.rda",
    "coupon_redemptions": "coupon_redemptions.rda",
}

ABS_API = "https://data.api.abs.gov.au/rest/data"

GCP_PROJECT = os.getenv("GCP_PROJECT", "")
GCP_LOCATION = os.getenv("GCP_LOCATION", "australia-southeast1")
GCS_BUCKET = os.getenv("GCS_BUCKET", "")
BQ_RAW_DATASET = os.getenv("BQ_RAW_DATASET", "pss_raw")
BQ_MART_DATASET = os.getenv("BQ_DATASET", "pss") + "_marts"

SEED = 42
