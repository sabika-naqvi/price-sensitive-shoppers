"""Will a household redeem a coupon from a campaign it is about to receive?

Trained on campaigns that had finished before the test campaigns began, so the test is honest:
every score is for a campaign the model has never seen, using only earlier behaviour.
"""
from __future__ import annotations

import logging

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from pss import config
from pss.results import save_json
from pss.warehouse import read_mart, write_result

log = logging.getLogger(__name__)

CUTOFF = pd.Timestamp("2017-10-01")     # train on campaigns finished before, test on those starting after
FIRST_START = pd.Timestamp("2017-02-01")  # earlier campaigns have under a month of purchase history
DATA_END = pd.Timestamp("2017-12-31")
MIN_OBSERVED_DAYS = 21                   # skip campaigns we can only watch for a few days

SKEWED = ["prior_baskets_per_week", "prior_spend_per_week", "spend_last_28_days", "days_since_last_trip",
          "prior_campaign_product_spend", "prior_coupon_lines", "prior_redemptions"]
PLAIN = ["prior_discount_spend_share", "prior_discount_depth", "prior_private_label_share",
         "prior_campaign_product_share", "prior_campaigns_received"]
NUMERIC = SKEWED + PLAIN
FEATURES = NUMERIC + ["campaign_type"]
LABELS = {
    "prior_baskets_per_week": "Shopping trips per week", "prior_spend_per_week": "Spend per week",
    "spend_last_28_days": "Spend in the last 28 days", "days_since_last_trip": "Days since last trip",
    "prior_campaign_product_spend": "Past spend on the campaign's products",
    "prior_coupon_lines": "Past items bought with a coupon", "prior_redemptions": "Past campaign coupons redeemed",
    "prior_discount_spend_share": "Share of spend on discount", "prior_discount_depth": "Average discount depth",
    "prior_private_label_share": "Share of spend on private label",
    "prior_campaign_product_share": "Share of spend on the campaign's products",
    "prior_campaigns_received": "Campaigns received before", "campaign_type": "Campaign type",
}


def split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    start, end = pd.to_datetime(df.start_date), pd.to_datetime(df.end_date)
    train = df[(start >= FIRST_START) & (end < CUTOFF)]
    observed = (DATA_END - start).dt.days + 1
    test = df[(start >= CUTOFF) & (observed >= MIN_OBSERVED_DAYS)]
    return train, test


def logistic(c: float = 0.1) -> Pipeline:
    log_then_scale = Pipeline([("fill", SimpleImputer(strategy="median")),
                               ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
                               ("scale", StandardScaler())])
    scale = Pipeline([("fill", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    prep = ColumnTransformer([("skewed", log_then_scale, SKEWED), ("plain", scale, PLAIN),
                              ("type", OneHotEncoder(handle_unknown="ignore"), ["campaign_type"])])
    return Pipeline([("prep", prep), ("model", LogisticRegression(C=c, max_iter=2000))])


def boosted(**params) -> Pipeline:
    settings = {"n_estimators": 200, "learning_rate": 0.03, "num_leaves": 7, "min_child_samples": 40,
                "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 5.0,
                "random_state": config.SEED, "verbose": -1, "n_jobs": 2} | params
    prep = ColumnTransformer([("num", "passthrough", NUMERIC),
                              ("type", OneHotEncoder(handle_unknown="ignore"), ["campaign_type"])])
    return Pipeline([("prep", prep), ("model", lgb.LGBMClassifier(**settings))])


def time_folds(train: pd.DataFrame, cuts=("2017-05-01", "2017-06-15", "2017-08-01")):
    """Inside the training period: fit on campaigns that started earlier, check on the later ones."""
    start = pd.to_datetime(train.start_date)
    edges = [pd.Timestamp(c) for c in cuts] + [CUTOFF]
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        yield np.flatnonzero(start < lo), np.flatnonzero((start >= lo) & (start < hi))


def cv_score(model, train: pd.DataFrame) -> float:
    scores = []
    for fit_idx, val_idx in time_folds(train):
        model.fit(train.iloc[fit_idx][FEATURES], train.iloc[fit_idx].redeemed)
        p = model.predict_proba(train.iloc[val_idx][FEATURES])[:, 1]
        scores.append(average_precision_score(train.iloc[val_idx].redeemed, p))
    return float(np.mean(scores))


def within_campaign_auc(df: pd.DataFrame, p: np.ndarray) -> float:
    """AUC inside each campaign, weighted by its number of redeemers. Targeting happens per campaign."""
    d = df.assign(p=p)
    parts = [(roc_auc_score(g.redeemed, g.p), g.redeemed.sum()) for _, g in d.groupby("campaign_id")
             if 0 < g.redeemed.sum() < len(g)]
    return float(np.average([a for a, _ in parts], weights=[w for _, w in parts]))


def top_k(y: np.ndarray, p: np.ndarray, share: float) -> dict:
    n = int(round(share * len(y)))
    order = np.argsort(-p, kind="stable")[:n]
    precision = y[order].mean()
    return {"share_targeted": share, "households_targeted": n, "precision": precision,
            "lift": precision / y.mean(), "share_of_redeemers_reached": y[order].sum() / y.sum()}


def evaluate(test: pd.DataFrame, p: np.ndarray) -> dict:
    y = test.redeemed.to_numpy()
    return {"roc_auc": roc_auc_score(y, p), "average_precision": average_precision_score(y, p),
            "within_campaign_auc": within_campaign_auc(test, p), "brier": brier_score_loss(y, np.clip(p, 0, 1)),
            "top_k": [top_k(y, p, s) for s in (0.05, 0.1, 0.2, 0.3)]}


def bootstrap(test: pd.DataFrame, preds: dict[str, np.ndarray], n_boot: int = 1000) -> dict:
    """Resample households, not rows, because one household can appear in several campaigns."""
    rng = np.random.default_rng(config.SEED)
    groups = [np.asarray(ix) for ix in test.reset_index(drop=True).groupby("household_id").indices.values()]
    y = test.redeemed.to_numpy()
    draws = {name: {"roc_auc": [], "precision_top_10": []} for name in preds}
    gap = []
    for _ in range(n_boot):
        idx = np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])
        for name, p in preds.items():
            draws[name]["roc_auc"].append(roc_auc_score(y[idx], p[idx]))
            draws[name]["precision_top_10"].append(top_k(y[idx], p[idx], 0.1)["precision"])
        gap.append(draws["gradient_boosting"]["roc_auc"][-1] - draws["logistic_regression"]["roc_auc"][-1])
    ci = {n: {m: list(np.percentile(v, [2.5, 97.5])) for m, v in d.items()} for n, d in draws.items()}
    return {"intervals": ci, "boosting_minus_logistic_auc": list(np.percentile(gap, [2.5, 50, 97.5]))}


def lift_curve(y: np.ndarray, p: np.ndarray) -> list[dict]:
    order = np.argsort(-p, kind="stable")
    hits = np.cumsum(y[order]) / y.sum()
    n = len(y)
    return [{"share_targeted": s / 100, "share_reached": float(hits[max(int(round(s / 100 * n)) - 1, 0)])}
            for s in range(5, 101, 5)]


def permutation_drop(model, test: pd.DataFrame, rounds: int = 20) -> list[dict]:
    rng = np.random.default_rng(config.SEED)
    base = roc_auc_score(test.redeemed, model.predict_proba(test[FEATURES])[:, 1])
    out = []
    for f in FEATURES:
        drops = []
        for _ in range(rounds):
            shuffled = test[FEATURES].copy()
            shuffled[f] = rng.permutation(shuffled[f].to_numpy())
            drops.append(base - roc_auc_score(test.redeemed, model.predict_proba(shuffled)[:, 1]))
        out.append({"feature": LABELS[f], "auc_drop": float(np.mean(drops))})
    return sorted(out, key=lambda r: -r["auc_drop"])


def run() -> dict:
    df = read_mart("mart_campaign_response")
    df[NUMERIC] = df[NUMERIC].astype(float)
    df = df.sort_values(["start_date", "campaign_id", "household_id"]).reset_index(drop=True)
    train, test = split(df)

    c_grid = {c: cv_score(logistic(c), train) for c in (0.01, 0.03, 0.1, 0.3, 1.0)}
    gb_grid = {(n, leaves): cv_score(boosted(n_estimators=n, num_leaves=leaves), train)
               for n in (50, 100, 200) for leaves in (4, 7, 15)}
    best_c, (best_n, best_leaves) = max(c_grid, key=c_grid.get), max(gb_grid, key=gb_grid.get)
    models = {"logistic_regression": logistic(best_c),
              "gradient_boosting": boosted(n_estimators=best_n, num_leaves=best_leaves)}
    preds = {}
    for name, model in models.items():
        model.fit(train[FEATURES], train.redeemed)
        preds[name] = model.predict_proba(test[FEATURES])[:, 1]
    # A rule a marketer could use today, without a model.
    preds["rule_past_redeemers_then_spend"] = (
        test.prior_redemptions + test.prior_spend_per_week.fillna(0).rank(pct=True) / 1.001).to_numpy()
    preds["rule_biggest_spenders"] = test.prior_spend_per_week.fillna(0).rank(pct=True).to_numpy()

    metrics = {name: evaluate(test, p) for name, p in preds.items()}
    for name in ("rule_past_redeemers_then_spend", "rule_biggest_spenders"):
        metrics[name].pop("brier")  # ranks are not probabilities
    chosen = max(models, key=lambda m: {"logistic_regression": max(c_grid.values()),
                                        "gradient_boosting": max(gb_grid.values())}[m])
    y = test.redeemed.to_numpy()
    results = {
        "train": {"rows": len(train), "campaigns": train.campaign_id.nunique(),
                  "households": train.household_id.nunique(),
                  "redemption_rate": train.redeemed.mean()},
        "test": {"rows": len(test), "campaigns": test.campaign_id.nunique(), "households": test.household_id.nunique(),
                 "redemption_rate": y.mean(), "redeemers": int(y.sum()),
                 "households_not_in_training": int((~test.drop_duplicates("household_id").household_id
                                                    .isin(train.household_id)).sum())},
        "left_out_rows": len(df) - len(train) - len(test),
        "tuning": {"logistic_c": best_c, "boosting_trees": best_n, "boosting_leaves": best_leaves,
                   "cv_average_precision": {"logistic_regression": max(c_grid.values()),
                                            "gradient_boosting": max(gb_grid.values())}},
        "chosen_on_training_folds": chosen,
        "metrics": metrics,
        "bootstrap": bootstrap(test, preds),
        "lift_curve": {name: lift_curve(y, p) for name, p in preds.items()},
        "permutation_importance": permutation_drop(models[chosen], test),
    }
    coefs = models["logistic_regression"]
    names = coefs.named_steps["prep"].get_feature_names_out()
    results["logistic_coefficients"] = dict(zip([n.split("__", 1)[1] for n in names],
                                                coefs.named_steps["model"].coef_[0], strict=True))
    tiers = read_mart("household_segments").set_index("household_id")
    by = test.assign(p=preds[chosen], segment=test.household_id.map(tiers.segment)).dropna(subset=["segment"])
    top = by.p >= np.sort(preds[chosen])[-int(round(0.2 * len(test)))]
    results["top_20pct_by_segment"] = (
        by.assign(top=top).groupby("segment").agg(offers=("top", "size"), targeted_rate=("top", "mean"),
                                                  redeemed_rate=("redeemed", "mean")).reset_index().to_dict("records"))
    save_json(results, "response_model")
    write_result(test[["household_id", "campaign_id", "campaign_type", "redeemed"]]
                 .assign(predicted_probability=preds[chosen]), "response_scores")
    log.info("chosen on training folds: %s; test AUC %.3f", chosen, metrics[chosen]["roc_auc"])
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
