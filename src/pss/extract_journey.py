"""Download The Complete Journey and store it unchanged in content, as Parquet, in data/raw."""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import pandas as pd
import pyreadr
import requests

from pss import config

log = logging.getLogger(__name__)

EXPECTED_ROWS = {
    "transactions": 1_469_307,
    "promotions": 20_940_529,
    "products": 92_331,
    "demographics": 801,
    "campaigns": 6_589,
    "campaign_descriptions": 27,
    "coupons": 116_204,
    "coupon_redemptions": 2_102,
}


def _to_plain_types(df: pd.DataFrame) -> pd.DataFrame:
    """R factors become text and R dates become dates, so any warehouse can read the file."""
    for col in df.columns:
        if isinstance(df[col].dtype, pd.CategoricalDtype):
            df[col] = df[col].astype(object).where(df[col].notna(), None)
        if col.endswith("_date"):
            df[col] = pd.to_datetime(df[col]).dt.date
    return df


def extract(name: str, out_dir: Path = config.RAW, force: bool = False) -> Path:
    out = out_dir / f"{name}.parquet"
    if out.exists() and not force:
        log.info("%s already extracted", name)
        return out
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = config.JOURNEY_FILES[name]
    response = requests.get(f"{config.JOURNEY_BASE}/{filename}", timeout=300)
    response.raise_for_status()
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / filename
        local.write_bytes(response.content)
        df = next(iter(pyreadr.read_r(str(local)).values()))
    df = _to_plain_types(df)
    if len(df) != EXPECTED_ROWS[name]:
        raise ValueError(f"{name}: expected {EXPECTED_ROWS[name]:,} rows, got {len(df):,}")
    df.to_parquet(out, index=False)
    log.info("%s: %s rows", name, f"{len(df):,}")
    return out


def main() -> None:
    for name in config.JOURNEY_FILES:
        extract(name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
