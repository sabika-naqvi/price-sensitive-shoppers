"""Group households with similar behaviour. Names are given after seeing the profiles."""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from pss import config
from pss.results import save_json
from pss.score import demand_panel, extra_units_at_10pct_off, price_elasticity
from pss.warehouse import read_mart, write_result

log = logging.getLogger(__name__)

FEATURES = ["discount_spend_share", "promo_response_index", "private_label_share",
            "trips_per_active_week", "avg_basket_value"]
LOGGED = ["promo_response_index", "trips_per_active_week", "avg_basket_value"]
N_SEGMENTS = 5  # the most groups before stability drops (0.91 at 5, 0.69 at 6)


def design_matrix(df: pd.DataFrame) -> np.ndarray:
    x = df[FEATURES].copy()
    x[LOGGED] = np.log(x[LOGGED])
    x = x.clip(x.quantile(0.01), x.quantile(0.99), axis=1)
    return StandardScaler().fit_transform(x)


def fit(x: np.ndarray, k: int, seed: int = config.SEED) -> KMeans:
    return KMeans(n_clusters=k, n_init=50, random_state=seed).fit(x)


def stability(x: np.ndarray, k: int, rounds: int = 20) -> float:
    """Refit on random 80% samples and check households land in the same groups (1 = identical)."""
    rng = np.random.default_rng(config.SEED)
    base = fit(x, k).labels_
    scores = []
    for i in range(rounds):
        idx = rng.choice(len(x), int(0.8 * len(x)), replace=False)
        scores.append(adjusted_rand_score(base, fit(x[idx], k, seed=i).predict(x)))
    return float(np.mean(scores))


def name_segments(profile: pd.DataFrame) -> dict[int, str]:
    """Rules that turn each profile into a name, so a rerun labels the same groups the same way."""
    names, left = {}, profile.copy()
    for label, column in [("Frequent top-up shoppers", "trips_per_active_week"),
                          ("Deal hunters", "discount_spend_share"),
                          ("Home brand savers", "private_label_share"),
                          ("Big-basket regulars", "avg_basket_value"),
                          ("Full-price shoppers", None)]:
        pick = left[column].idxmax() if column else left.index[0]
        names[pick] = label
        left = left.drop(pick)
    return names


def run() -> pd.DataFrame:
    df = read_mart("household_scores")
    x = design_matrix(df)
    search = [{"k": k, "silhouette": silhouette_score(x, fit(x, k).labels_), "stability": stability(x, k)}
              for k in range(2, 8)]
    df["cluster"] = fit(x, N_SEGMENTS).labels_
    profile = df.groupby("cluster")[FEATURES].median()
    df["segment"] = df.cluster.map(name_segments(profile))
    channels = read_mart("mart_channel_chances").merge(df[["household_id", "segment"]], on="household_id")
    ratio = channels.groupby("segment")[["mh_numerator", "mh_denominator"]].sum()
    demo = read_mart("mart_household_demographics")
    d = df.merge(demo, on="household_id")
    g = df.groupby("segment")
    table = g[[*FEATURES, "spend", "baskets", "discount_depth", "price_sensitivity_score"]].median()
    table["households"] = g.size()
    table["share_of_households"] = table.households / len(df)
    table["share_of_spend"] = g.spend.sum() / df.spend.sum()
    table["share_of_discount"] = g.loyalty_discount.sum() / df.loyalty_discount.sum()
    table["promotion_buying_ratio"] = ratio.mh_numerator / ratio.mh_denominator
    demand, lookup = read_mart("mart_product_week_demand"), df.set_index("household_id").segment
    table["price_elasticity"] = [price_elasticity(demand_panel(demand, lookup, name)) for name in table.index]
    table["extra_units_pct"] = table.price_elasticity.map(extra_units_at_10pct_off)
    got = df[df.campaigns_received > 0].groupby("segment")
    table["redeemed_any_campaign"] = got.campaigns_redeemed.apply(lambda s: (s > 0).mean())
    table["under_35k_income"] = d.groupby("segment").income_group.apply(lambda s: (s == "1 Under 35K").mean())
    table["households_with_demographics"] = d.groupby("segment").size()
    table = table.sort_values("price_sensitivity_score", ascending=False)
    save_json({"search": search, "chosen_k": N_SEGMENTS, "segments": table.reset_index().to_dict("records")},
              "segments")
    write_result(df[["household_id", "segment", "tier", "price_sensitivity_score"]], "household_segments")
    log.info("segments: %s", table.households.to_dict())
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
