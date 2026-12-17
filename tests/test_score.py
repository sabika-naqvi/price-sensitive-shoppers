import numpy as np
import pandas as pd
import pytest

from pss.score import TIERS, demand_panel, extra_units_at_10pct_off, percentile_score, price_elasticity, to_tiers


def test_score_runs_from_low_to_high():
    df = pd.DataFrame({"a": [1, 2, 3, 4], "b": [10, 20, 30, 40]})
    assert percentile_score(df, ["a", "b"]).tolist() == [25, 50, 75, 100]


def test_missing_signal_is_left_out_not_treated_as_zero():
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0], "b": [np.nan, 1.0, 2.0, 3.0]})
    assert percentile_score(df, ["a", "b"])[0] == 25


def test_tiers_are_equal_thirds():
    assert to_tiers(pd.Series(range(300))).value_counts().tolist() == [100, 100, 100]


def synthetic_panel(elasticity: float, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(p, w, rng.uniform(1, 3)) for p in range(60) for w in range(26)]
    panel = pd.DataFrame(rows, columns=["product_id", "week", "price"])
    base = rng.uniform(2, 4, 60)[panel.product_id]
    panel["log_price"] = np.log(panel.price)
    panel["y"] = rng.poisson(np.exp(base + elasticity * panel.log_price + 0.02 * panel.week))
    return panel


@pytest.mark.parametrize("truth", [-0.8, -2.5])
def test_elasticity_recovers_a_known_answer(truth):
    assert price_elasticity(synthetic_panel(truth)) == pytest.approx(truth, abs=0.08)


def test_group_price_comes_from_other_groups_only():
    demand = pd.DataFrame({"product_id": ["p"] * 2, "week": [27, 27], "household_id": ["deal", "other"],
                           "units": [100, 1], "paid_at_loyalty_price": [50.0, 2.0]})
    tier = pd.Series({"deal": TIERS[2], "other": TIERS[0]})
    panel = demand_panel(demand, tier, TIERS[2], min_weeks=1)
    assert panel.price.iloc[0] == 2.0


def test_plain_language_conversion():
    assert extra_units_at_10pct_off(-1) == pytest.approx(11.11, abs=0.01)
