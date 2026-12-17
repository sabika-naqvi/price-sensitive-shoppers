"""Static charts for the README."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from pss import config

BLUE, GREY, INK, SOFT = "#257de0", "#bdbbb2", "#191919", "#666666"
SHADES = {"Least sensitive": "#b6d5f8", "Middle": "#6aabf1", "Most sensitive": BLUE}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#c9c7bf", "text.color": INK,
                     "axes.labelcolor": SOFT, "xtick.color": SOFT, "ytick.color": INK, "savefig.dpi": 160})


def table(name: str) -> pd.DataFrame:
    return pd.read_csv(config.ROOT / "reports" / "dashboard" / f"{name}.csv")


def titled(ax, title: str, subtitle: str) -> None:
    ax.set_title(f"{title}\n", loc="left", fontsize=12.5, fontweight="bold", color=INK)
    ax.text(0, 1.03, subtitle, transform=ax.transAxes, color=SOFT, fontsize=9.5)


def save(fig, name: str) -> None:
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES / f"{name}.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def price_response() -> None:
    d = table("price_response")
    fig, ax = plt.subplots(figsize=(7.6, 2.7))
    ax.barh(d.group, d.extra_units_pct, color=[SHADES[g] for g in d.group], height=0.5,
            xerr=[d.extra_units_pct - d.range_low, d.range_high - d.extra_units_pct],
            error_kw={"ecolor": INK, "capsize": 3, "elinewidth": 1.1})
    for g, v, hi in zip(d.group, d.extra_units_pct, d.range_high, strict=True):
        ax.text(hi + 0.8, g, f"{v:.0f}%", va="center", fontweight="bold")
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(left=False)
    titled(ax, "The most sensitive third responds almost three times as much to a lower price",
           "Extra units bought when a product is 10% cheaper, with 95% ranges")
    save(fig, "price_response")


def redeemers() -> None:
    d = table("redeemers_reached")
    fig, ax = plt.subplots(figsize=(7.6, 3.9))
    ax.plot([0, 100], [0, 100], ls="--", lw=1.2, color="#888888")
    ax.plot(d.households_sent_pct, d.past_redeemers_first_pct, color=GREY, lw=2)
    ax.plot(d.households_sent_pct, d.model_pct, color=BLUE, lw=2.4)
    ten = d[d.households_sent_pct == 10].iloc[0]
    ax.plot(10, ten.model_pct, "o", color=BLUE, ms=7)
    ax.text(8.5, ten.model_pct + 3, f"{ten.model_pct:.0f}%", ha="right", fontweight="bold")
    ax.text(27, 82, "Model", fontweight="bold")
    ax.text(29, 54, "Past redeemers first", color=SOFT)
    ax.text(64, 50, "At random", color=SOFT)
    ax.grid(axis="y", color="#ecebe6")
    ax.set_axisbelow(True)
    ax.set_xlabel("Households sent the campaign, best prospects first (%)")
    titled(ax, "Sending to the top 10% of households reaches 45% of those who redeem",
           "Share of all redeemers reached (%), seven campaigns the model had never seen")
    save(fig, "redeemers_reached")


def food() -> None:
    d = table("australia_food")
    fig, ax = plt.subplots(figsize=(7.6, 3.3))
    x = pd.to_datetime(d.month)
    ax.plot(x, d.food_price_growth_pct, color=GREY, lw=2)
    ax.plot(x, d.food_spending_growth_pct, color=BLUE, lw=2.4)
    last = d.iloc[-1]
    pad = pd.Timedelta(days=8)
    ax.set_xticks(x.iloc[::6], [f"{d:%b %Y}" for d in x.iloc[::6]])
    ax.text(x.iloc[-1] + pad, last.food_price_growth_pct + 0.15, f"Food prices {last.food_price_growth_pct}%",
            color=SOFT)
    ax.text(x.iloc[-1] + pad, last.food_spending_growth_pct - 0.6, f"Food spending {last.food_spending_growth_pct}%",
            fontweight="bold")
    ax.set_ylim(0, 8)
    ax.grid(axis="y", color="#ecebe6")
    ax.set_axisbelow(True)
    titled(ax, "Growth in Australian food spending has fallen to the pace of food prices",
           "Change from a year earlier (%)")
    save(fig, "australia_food")


if __name__ == "__main__":
    price_response()
    redeemers()
    food()
