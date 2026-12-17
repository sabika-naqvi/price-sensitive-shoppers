"""Price sensitivity score, and the tests of whether it measures anything real."""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from pss import config
from pss.results import save_json
from pss.warehouse import read_mart, write_result

log = logging.getLogger(__name__)

SIGNALS = {
    "discount_spend_share": "Share of spend bought on discount",
    "promo_response_index": "Extra buying when in the mailer or on display",
    "coupon_redemption_rate": "Coupon redemption rate",
    "private_label_share": "Share of spend on private label",
}
# Campaigns cluster late in the year, so coupons cannot be measured fairly in each half.
HALF_SIGNALS = ["discount_spend_share", "promo_response_index", "private_label_share"]
TIERS = ["Least sensitive", "Middle", "Most sensitive"]
MIN_BASKETS, MIN_WEEKS = 10, 8
MIN_BASKETS_HALF, MIN_WEEKS_HALF = 8, 6


def percentile_score(df: pd.DataFrame, signals: list[str]) -> pd.Series:
    """Average percentile rank (0 to 100) across the signals a household has.

    Ranks put every signal on the same scale and stop outliers dominating. A household that was
    never sent a campaign has no redemption rate, so its score uses the other signals.
    """
    # Rounding keeps true ties tied: sums can differ in the 16th decimal place between runs.
    ranks = pd.concat([df[s].round(9).rank(pct=True) for s in signals], axis=1)
    return 100 * ranks.mean(axis=1, skipna=True)


def to_tiers(score: pd.Series) -> pd.Series:
    return pd.qcut(score, 3, labels=TIERS).astype(str)


def demand_panel(demand: pd.DataFrame, tier: pd.Series, name: str, min_weeks: int = 24) -> pd.DataFrame:
    """Units bought by one tier per product and week, beside the price OTHER tiers paid.

    Using other households' price matters: if a tier's own purchases set the average price, buying
    on special would lower that price and fake a price response.
    """
    d = demand.assign(tier=demand.household_id.map(tier)).dropna(subset=["tier"])
    others = d[d.tier != name].groupby(["product_id", "week"])[["units", "paid_at_loyalty_price"]].sum()
    others = others[(others.units > 0) & (others.paid_at_loyalty_price > 0)]
    price = (others.paid_at_loyalty_price / others.units).rename("price")
    units = d[d.tier == name].groupby(["product_id", "week"]).units.sum().rename("y")
    panel = price.to_frame().join(units).fillna({"y": 0.0}).reset_index()
    per_product = panel.groupby("product_id").agg(weeks=("week", "size"), total=("y", "sum"))
    keep = per_product[(per_product.weeks >= min_weeks) & (per_product.total > 0)].index
    panel = panel[panel.product_id.isin(keep)]
    return panel.assign(log_price=np.log(panel.price))


def price_elasticity(panel: pd.DataFrame, weights: np.ndarray | None = None) -> float:
    """Poisson regression of units on log price with product and week effects.

    Compares a product with itself across weeks. Elasticity of -2 means a 10% lower price goes with
    roughly 20% more units.
    """
    product = pd.factorize(panel.product_id)[0]
    week = pd.factorize(panel.week)[0]
    y, x = panel.y.to_numpy(), panel.log_price.to_numpy()
    w = np.ones_like(y) if weights is None else weights
    use = w > 0
    product, week, y, x, w = product[use], week[use], y[use], x[use], w[use]
    product = np.unique(product, return_inverse=True)[1]
    a, b, beta = np.zeros(product.max() + 1), np.zeros(week.max() + 1), 0.0
    for _ in range(500):
        mu = w * np.exp(beta * x + a[product] + b[week])
        a += np.log(np.bincount(product, w * y) / np.bincount(product, mu))
        mu = w * np.exp(beta * x + a[product] + b[week])
        b += np.log(np.bincount(week, w * y) / np.bincount(week, mu))
        mu = w * np.exp(beta * x + a[product] + b[week])
        centred = x - (np.bincount(product, mu * x) / np.bincount(product, mu))[product]
        step = (centred * (w * y - mu)).sum() / (mu * centred**2).sum()
        beta += step
        if abs(step) < 1e-6:
            break
    return float(beta)


def extra_units_at_10pct_off(elasticity: float) -> float:
    """Plain-language version of an elasticity: extra units (%) that go with a 10% lower price."""
    return 100 * (0.9**elasticity - 1)


def elasticity_by_tier(demand: pd.DataFrame, tier: pd.Series, n_boot: int = 200) -> list[dict]:
    rng = np.random.default_rng(config.SEED)
    out = []
    for name in TIERS:
        panel = demand_panel(demand, tier, name)
        codes = pd.factorize(panel.product_id)[0]
        n = codes.max() + 1
        boots = []
        for _ in range(n_boot):
            draw = np.bincount(rng.integers(0, n, n), minlength=n).astype(float)
            boots.append(price_elasticity(panel, draw[codes]))
        lo, hi = np.percentile(boots, [2.5, 97.5])
        point = price_elasticity(panel)
        out.append({"tier": name, "elasticity": point, "ci_low": lo, "ci_high": hi, "products": int(n),
                    "extra_units_pct": extra_units_at_10pct_off(point),
                    "extra_units_ci_low": extra_units_at_10pct_off(hi),
                    "extra_units_ci_high": extra_units_at_10pct_off(lo)})
    return out


def channel_by_tier(channels: pd.DataFrame, tier: pd.Series, n_boot: int = 1000) -> list[dict]:
    """How many times more likely a household is to buy a usual product when it is promoted."""
    rng = np.random.default_rng(config.SEED)
    d = channels.assign(tier=channels.household_id.map(tier)).dropna(subset=["tier"])
    out = []
    for channel in ["Mailer only", "Display only", "Mailer and display"]:
        for name in TIERS:
            g = d[(d.channel == channel) & (d.tier == name)]
            num, den = g.mh_numerator.to_numpy(float), g.mh_denominator.to_numpy(float)
            idx = rng.integers(0, len(g), (n_boot, len(g)))
            boots = num[idx].sum(1) / den[idx].sum(1)
            lo, hi = np.percentile(boots, [2.5, 97.5])
            out.append({"channel": channel, "tier": name, "ratio": num.sum() / den.sum(),
                        "ci_low": lo, "ci_high": hi, "households": len(g)})
    return out


def discount_split(second: pd.DataFrame, tier: pd.Series) -> list[dict]:
    g = second.assign(tier=second.household_id.map(tier)).dropna(subset=["tier"]).groupby("tier")
    t = g.agg(households=("household_id", "size"), spend=("spend", "sum"),
              shelf=("shelf_value", "sum"), discount=("loyalty_discount", "sum")).loc[TIERS]
    t["discount_depth"] = t.discount / t.shelf
    t["share_of_discount"] = t.discount / t.discount.sum()
    t["share_of_spend"] = t.spend / t.spend.sum()
    t["discount_per_household"] = t.discount / t.households
    return t.reset_index().to_dict("records")


def run() -> pd.DataFrame:
    features = read_mart("mart_household_features")
    active = features[(features.baskets >= MIN_BASKETS) & (features.active_weeks >= MIN_WEEKS)].copy()
    active["price_sensitivity_score"] = percentile_score(active, list(SIGNALS))
    active["tier"] = to_tiers(active.price_sensitivity_score)

    halves = read_mart("mart_household_halves")
    halves = halves[(halves.baskets >= MIN_BASKETS_HALF) & (halves.active_weeks >= MIN_WEEKS_HALF)]
    first = halves[halves.half == 1].set_index("household_id")
    second = halves[halves.half == 2].set_index("household_id")
    first_score = percentile_score(first, HALF_SIGNALS)
    second_score = percentile_score(second, HALF_SIGNALS)
    both = first.index.intersection(second.index)
    tier = to_tiers(first_score)

    no_coupon = percentile_score(active, HALF_SIGNALS)
    results = {
        "households_total": int(len(features)),
        "households_scored": int(len(active)),
        "households_in_both_halves": int(len(both)),
        "households_first_half": int(len(first)),
        "signal_correlations": active[list(SIGNALS)].corr("spearman").round(3).to_dict(),
        "score_correlation_with_spend": active.price_sensitivity_score.corr(active.spend, "spearman"),
        "score_correlation_with_trips": active.price_sensitivity_score.corr(active.trips_per_active_week, "spearman"),
        "split_half_reliability": first_score[both].corr(second_score[both], "spearman"),
        "split_half_by_signal": {s: first.loc[both, s].corr(second.loc[both, s], "spearman") for s in HALF_SIGNALS},
        "rank_correlation_without_coupons": active.price_sensitivity_score.corr(no_coupon, "spearman"),
        "tier_medians": active.groupby("tier")[[*SIGNALS, "spend", "baskets", "avg_basket_value", "discount_depth"]]
        .median().loc[TIERS].reset_index().to_dict("records"),
        "second_half_discounts_by_first_half_tier": discount_split(second.reset_index(), tier),
        "second_half_elasticity_by_first_half_tier": elasticity_by_tier(read_mart("mart_product_week_demand"), tier),
        "second_half_channel_response_by_first_half_tier": channel_by_tier(read_mart("mart_channel_chances"), tier),
        "overall": {
            "grocery_spend": float(features.spend.sum()),
            "loyalty_discount": float(features.loyalty_discount.sum()),
            "discount_depth": float(features.loyalty_discount.sum() / features.shelf_value.sum()),
            "discount_spend_share": float(np.average(features.discount_spend_share, weights=features.spend)),
        },
    }
    save_json(results, "score")
    write_result(active, "household_scores")
    log.info("scored %s households, split-half %.2f", len(active), results["split_half_reliability"])
    return active


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
