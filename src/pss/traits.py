"""Which household traits go with a higher score? Uses the households that shared demographics."""
from __future__ import annotations

import logging

import numpy as np
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests

from pss.results import save_json
from pss.warehouse import read_mart

log = logging.getLogger(__name__)

AGE = {"19-24": "Under 35", "25-34": "Under 35", "35-44": "35 to 54", "45-54": "35 to 54",
       "55-64": "55 and over", "65+": "55 and over"}
INCOME = {"1 Under 35K": "Under $35K", "2 35K to 74K": "$35K to $74K",
          "3 75K to 124K": "$75K to $124K", "4 125K and over": "$125K and over"}


def group_means(df, column, order):
    out = []
    for level in order:
        x = df.loc[df[column] == level, "price_sensitivity_score"]
        half = 1.96 * x.std(ddof=1) / np.sqrt(len(x))
        out.append({"group": level, "households": len(x), "mean_score": x.mean(),
                    "ci_low": x.mean() - half, "ci_high": x.mean() + half})
    return out


def run() -> dict:
    scores = read_mart("household_scores")
    demo = read_mart("mart_household_demographics")
    df = scores.merge(demo, on="household_id")
    df["income"] = df.income_group.map(INCOME)
    df["age"] = df.age_band.map(AGE)
    df["kids"] = np.where(df.has_kids == 1, "Has kids", "No kids")
    df["size"] = df.household_size.replace({"4": "4 or more", "5+": "4 or more"})
    df["log_trips"] = np.log(df.trips_per_active_week)
    df["log_basket"] = np.log(df.avg_basket_value)
    df["adults_2plus"] = df.household_comp.str.startswith("2").astype(int)

    formula = ("price_sensitivity_score ~ C(income, Treatment('$125K and over')) "
               "+ C(age, Treatment('35 to 54')) + has_kids + adults_2plus + log_trips + log_basket")
    model = smf.ols(formula, df).fit(cov_type="HC3")
    who_they_are = smf.ols("price_sensitivity_score ~ C(income_band) + C(age_band) + C(household_size) "
                           "+ C(kids_count)", df).fit()
    names = {
        "C(income, Treatment('$125K and over'))[T.Under $35K]": "Income under $35K (vs $125K and over)",
        "C(income, Treatment('$125K and over'))[T.$35K to $74K]": "Income $35K to $74K (vs $125K and over)",
        "C(income, Treatment('$125K and over'))[T.$75K to $124K]": "Income $75K to $124K (vs $125K and over)",
        "C(age, Treatment('35 to 54'))[T.Under 35]": "Under 35 (vs 35 to 54)",
        "C(age, Treatment('35 to 54'))[T.55 and over]": "55 and over (vs 35 to 54)",
        "has_kids": "Has kids", "adults_2plus": "Two adults (vs one)",
        "log_trips": "Trips per week (doubling)", "log_basket": "Basket value (doubling)",
    }
    adjusted = dict(zip(names, multipletests(model.pvalues[list(names)], method="holm")[1], strict=True))
    effects = []
    for key, label in names.items():
        scale = np.log(2) if key.startswith("log_") else 1.0
        lo, hi = model.conf_int().loc[key] * scale
        effects.append({"trait": label, "effect_points": model.params[key] * scale,
                        "ci_low": lo, "ci_high": hi, "p_holm": adjusted[key]})
    others = scores[~scores.household_id.isin(demo.household_id)]
    results = {
        "households": len(df),
        "r_squared": model.rsquared,
        "demographics_only_r_squared": who_they_are.rsquared,
        "demographics_only_adjusted_r_squared": who_they_are.rsquared_adj,
        "by_income": group_means(df, "income", list(INCOME.values())),
        "by_age": group_means(df, "age", ["Under 35", "35 to 54", "55 and over"]),
        "by_size": group_means(df, "size", ["1", "2", "3", "4 or more"]),
        "by_kids": group_means(df, "kids", ["No kids", "Has kids"]),
        "regression": effects,
        "median_spend_with_demographics": df.spend.median(),
        "median_spend_without_demographics": others.spend.median(),
        "mean_score_with_demographics": df.price_sensitivity_score.mean(),
        "mean_score_without_demographics": others.price_sensitivity_score.mean(),
    }
    save_json(results, "traits")
    log.info("traits: n=%s, R2=%.3f", len(df), model.rsquared)
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
