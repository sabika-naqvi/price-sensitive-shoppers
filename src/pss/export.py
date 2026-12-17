"""Summary tables behind the report, the README charts and the Tableau dashboard."""
from __future__ import annotations

import argparse
import logging

import pandas as pd

from pss import config
from pss.results import load_json
from pss.warehouse import read_mart

log = logging.getLogger(__name__)
OUT = config.ROOT / "reports" / "dashboard"


def pct(x: float) -> float:
    return round(100 * x, 2)


def shopper_tables() -> dict[str, pd.DataFrame]:
    score, traits, seg, model = (load_json(n) for n in ("score", "traits", "segments", "response_model"))
    split = {r["tier"]: r for r in score["second_half_discounts_by_first_half_tier"]}
    out = {"price_response": pd.DataFrame([{
        "group": r["tier"], "extra_units_pct": round(r["extra_units_pct"], 1),
        "range_low": round(r["extra_units_ci_low"], 1), "range_high": round(r["extra_units_ci_high"], 1),
        "share_of_spend_pct": pct(split[r["tier"]]["share_of_spend"]),
        "share_of_discount_pct": pct(split[r["tier"]]["share_of_discount"]),
        "average_discount_pct": pct(split[r["tier"]]["discount_depth"]),
        "households": split[r["tier"]]["households"],
    } for r in score["second_half_elasticity_by_first_half_tier"]])}
    out["channel_response"] = pd.DataFrame([{
        "channel": r["channel"], "group": r["tier"], "extra_buying_pct": pct(r["ratio"] - 1),
        "range_low": pct(r["ci_low"] - 1), "range_high": pct(r["ci_high"] - 1),
    } for r in score["second_half_channel_response_by_first_half_tier"]])
    out["segments"] = pd.DataFrame([{
        "segment": r["segment"], "households": r["households"],
        "share_of_households_pct": pct(r["share_of_households"]), "share_of_spend_pct": pct(r["share_of_spend"]),
        "share_of_discount_pct": pct(r["share_of_discount"]), "extra_units_pct": round(r["extra_units_pct"], 1),
        "promotion_lift_pct": pct(r["promotion_buying_ratio"] - 1), "redeemed_pct": pct(r["redeemed_any_campaign"]),
        "discount_spend_pct": pct(r["discount_spend_share"]), "home_brand_pct": pct(r["private_label_share"]),
        "trips_per_week": round(r["trips_per_active_week"], 1), "basket_usd": round(r["avg_basket_value"], 1),
    } for r in seg["segments"]])
    out["household_traits"] = pd.DataFrame([{
        "trait": label, "group": r["group"], "score": round(r["mean_score"], 1),
        "range_low": round(r["ci_low"], 1), "range_high": round(r["ci_high"], 1), "households": r["households"],
    } for key, label in [("by_income", "Income"), ("by_age", "Age"), ("by_size", "Household size"),
                         ("by_kids", "Children")] for r in traits[key]])
    chosen, rule = model["chosen_on_training_folds"], "rule_past_redeemers_then_spend"
    curve = {k: [0.0, *[p["share_reached"] for p in model["lift_curve"][k]]] for k in (chosen, rule)}
    out["redeemers_reached"] = pd.DataFrame({
        "households_sent_pct": range(0, 101, 5),
        "model_pct": [pct(v) for v in curve[chosen]], "past_redeemers_first_pct": [pct(v) for v in curve[rule]]})
    names = {"logistic_regression": "Logistic regression (chosen)", "gradient_boosting": "Gradient boosted trees",
             rule: "Rule: past redeemers first", "rule_biggest_spenders": "Rule: biggest spenders first"}
    out["model_results"] = pd.DataFrame([{
        "approach": names[k], "auc": round(m["roc_auc"], 3),
        "auc_low": round(model["bootstrap"]["intervals"][k]["roc_auc"][0], 3),
        "auc_high": round(model["bootstrap"]["intervals"][k]["roc_auc"][1], 3),
        "top_10_redeemed_pct": pct(m["top_k"][1]["precision"]), "top_10_lift": round(m["top_k"][1]["lift"], 1),
        "everyone_redeemed_pct": pct(model["test"]["redemption_rate"]),
    } for k, m in model["metrics"].items()])
    return out


def australia_tables() -> dict[str, pd.DataFrame]:
    out = {}
    spend = read_mart("mart_australia_spending")
    spend = spend[(spend.measure == "change_through_year_pct") & ~spend.category_code.isin(["1", "2", "3", "4"])]
    wide = spend.pivot(index="category_name", columns="price_basis", values="obs_value").reset_index()
    out["australia_categories"] = wide.rename(columns={
        "category_name": "category", "current_price": "spending_change_pct", "volume": "amount_bought_change_pct"
    })[["category", "spending_change_pct", "amount_bought_change_pct"]].assign(
        spending_month=spend[spend.price_basis == "current_price"].time_period.max(),
        amount_quarter=spend[spend.price_basis == "volume"].time_period.max())
    food = read_mart("mart_australia_food").dropna(subset=["food_spending_growth_pct", "food_price_growth_pct"])
    out["australia_food"] = food.sort_values("time_period")[
        ["time_period", "food_spending_growth_pct", "food_price_growth_pct"]].rename(
        columns={"time_period": "month"}).round(1)
    return out


def run(only_australia: bool = False) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tables = australia_tables() if only_australia else shopper_tables() | australia_tables()
    for name, df in tables.items():
        df.to_csv(OUT / f"{name}.csv", index=False)
        log.info("%s.csv: %s rows", name, len(df))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--only-australia", action="store_true", help="Refresh just the ABS tables")
    run(parser.parse_args().only_australia)
