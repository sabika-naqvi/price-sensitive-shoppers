import json
from pathlib import Path

import pandas as pd
import pytest

from pss import config
from pss.extract_abs import COLUMNS, parse_sdmx_json

FIXTURE = Path(__file__).parent / "fixtures" / "hsi_m_2026_09_to_10.json"


def test_sdmx_positions_are_decoded_to_names():
    df = parse_sdmx_json(json.loads(FIXTURE.read_text()), "HSI_M")
    food = df[(df.category_code == "10") & (df.time_period == "2026-10")]
    assert list(df.columns) == COLUMNS
    assert food.category_name.item() == "Food"
    assert food.obs_value.item() == 3.4


@pytest.mark.parametrize("category", ["TOT", "10", "60"])
def test_snapshot_levels_agree_with_published_growth(category):
    """Growth worked out from the dollar series must match the growth rate the ABS publishes."""
    df = pd.read_csv(config.ABS_SNAPSHOT / "abs_observations.csv", dtype={"measure": str, "category_code": str})
    monthly = df[(df.dataflow == "HSI_M") & (df.category_code == category)]
    dollars = monthly[monthly.measure == "7"].sort_values("time_period").obs_value.to_numpy()
    published = monthly[monthly.measure == "9"].sort_values("time_period").obs_value.iloc[-1]
    assert 100 * (dollars[-1] / dollars[-13] - 1) == pytest.approx(published, abs=0.051)
