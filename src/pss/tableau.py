"""Build the Tableau dashboard: a packaged workbook (.twbx) with its data inside.

The workbook is plain XML in the 2023.3 workbook format (version 18.1), which every later Tableau
Desktop and Tableau Public opens and upgrades. Tableau Public only opens workbooks whose data is an
extract, so each table goes in twice: as a CSV (the source) and as a Hyper extract that the workbook
reads. The dashboard can be rebuilt from the latest results like everything else in the project.
"""
from __future__ import annotations

import logging
import tempfile
import uuid
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape as _escape

import pandas as pd

from pss import config
from pss.export import OUT as SUMMARY
from pss.warehouse import read_mart

log = logging.getLogger(__name__)
OUT = config.ROOT / "tableau"
WORKBOOK = "price_sensitive_shoppers.twbx"
VERSION = "18.1"
SOURCE_BUILD = "2023.3.0 (20233.23.1017.0948)"
EXTRACTS = "Data/Extracts"

BLUE, MID, PALE, GREY, INK, SOFT = "#257de0", "#6aabf1", "#b6d5f8", "#bdbbb2", "#191919", "#666666"
TIER_COLOURS = {"Most sensitive": BLUE, "Middle": MID, "Least sensitive": PALE}
SEGMENT_COLOURS = {"Deal hunters": "#257de0", "Frequent top-up shoppers": "#e8833a", "Home brand savers": "#2a9d74",
                   "Big-basket regulars": "#8a63c9", "Full-price shoppers": "#a8a69d"}


def esc(text: object) -> str:
    return _escape(str(text), {"'": "&apos;", '"': "&quot;", "\n": "&#10;"})


# ---------------------------------------------------------------- data


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(SUMMARY / f"{name}.csv")


def percent(x: float, places: int = 0) -> str:
    return f"{x:.{places}f}%"


def ordered(df: pd.DataFrame, column: str, values: list[str], name: str) -> pd.DataFrame:
    return df.assign(**{name: df[column].map({v: i for i, v in enumerate(values, 1)})})


SHORT_CATEGORIES = {  # Tableau cuts longer row labels short
    "Total": "All spending", "Miscellaneous goods and services": "Other goods and services",
    "Hotels, cafes and restaurants": "Cafes and restaurants", "Alcoholic beverages and tobacco": "Alcohol and tobacco",
    "Furnishings and household equipment": "Furnishings", "Recreation and culture": "Recreation"}


def tables() -> dict[str, pd.DataFrame]:
    tiers = list(TIER_COLOURS)
    price, seg, model = load("price_response"), load("segments"), load("model_results")
    food = load("australia_food")
    least = price.set_index("group").loc["Least sensitive"]
    most = price.set_index("group").loc["Most sensitive"]
    best, latest = model.iloc[0], food.iloc[-1]
    latest_month = pd.Timestamp(latest.month).strftime("%b %Y")

    out = {"headlines": pd.DataFrame({
        "order": [1, 2, 3, 4],
        "headline": ["Extra units bought by the most sensitive third at 10% off",
                     "Extra units bought by the least sensitive third at 10% off",
                     "Share of discount dollars going to the least sensitive third",
                     "Coupon redemption among the model's top 10%"],
        "value": [percent(most.extra_units_pct), percent(least.extra_units_pct),
                  percent(least.share_of_discount_pct), percent(best.top_10_redeemed_pct)],
        "note": ["July to December, groups set on January to June", "July to December, groups set on January to June",
                 f"They account for {percent(least.share_of_spend_pct)} of spending",
                 f"Against {percent(best.everyone_redeemed_pct)} for everyone sent a coupon"]})}

    price = ordered(price, "group", tiers, "order")
    out["price_response"] = pd.DataFrame({
        "group": price.group, "order": price.order, "extra_units": price.extra_units_pct / 100,
        "range_low": price.range_low / 100, "range_high": price.range_high / 100,
        "average_discount": price.average_discount_pct / 100})

    ch = ordered(ordered(load("channel_response"), "group", tiers[::-1], "group_order"), "channel",
                 ["Mailer only", "Display only", "Mailer and display"], "channel_order")
    out["channel_response"] = pd.DataFrame({
        "channel": ch.channel, "channel_order": ch.channel_order, "group": ch.group, "group_order": ch.group_order,
        "extra_buying": ch.extra_buying_pct / 100, "range_low": ch.range_low / 100, "range_high": ch.range_high / 100})

    shares = seg.melt("segment", ["share_of_spend_pct", "share_of_discount_pct"], "measure", "share")
    shares["measure"] = shares.measure.map({"share_of_spend_pct": "Share of spending",
                                            "share_of_discount_pct": "Share of discounts"})
    out["discount_shares"] = ordered(shares.assign(share=shares.share / 100), "segment", list(SEGMENT_COLOURS), "order")

    facts = [("share_of_households_pct", "Share of households"), ("extra_units_pct", "Extra units at 10% off"),
             ("promotion_lift_pct", "Extra buying when promoted"), ("redeemed_pct", "Redeemed a coupon"),
             ("discount_spend_pct", "Spending on discount"), ("home_brand_pct", "Spending on home brand"),
             ("basket_usd", "Typical basket, US$")]
    out["segment_facts"] = pd.DataFrame([
        {"segment": r.segment, "segment_order": i, "fact": label, "fact_order": j,
         "display": f"${getattr(r, c):.0f}" if c == "basket_usd" else percent(getattr(r, c))}
        for i, r in enumerate(seg.itertuples(), 1) for j, (c, label) in enumerate(facts, 1)])

    curve = load("redeemers_reached").assign(random=lambda d: d.households_sent_pct)
    curve = curve.rename(columns={"model_pct": "Model", "past_redeemers_first_pct": "Past redeemers first",
                                  "random": "Picking at random"})
    curve = curve.melt("households_sent_pct", ["Model", "Past redeemers first", "Picking at random"],
                       "approach", "redeemers_reached")
    out["redeemers_reached"] = pd.DataFrame({
        "households_sent": curve.households_sent_pct / 100, "approach": curve.approach,
        "redeemers_reached": curve.redeemers_reached / 100})

    out["model_results"] = pd.DataFrame({
        "approach": model.approach, "order": range(1, len(model) + 1), "auc": model.auc,
        "auc_low": model.auc_low, "auc_high": model.auc_high,
        "redeemed_in_top_10": model.top_10_redeemed_pct / 100,
        "chosen": ["Chosen model"] + ["Other approaches"] * (len(model) - 1)})

    food = food.rename(columns={"food_spending_growth_pct": "Food spending", "food_price_growth_pct": "Food prices"})
    food = food.melt("month", ["Food spending", "Food prices"], "series", "growth")
    out["australia_food"] = food.assign(month=food.month + "-01", growth=food.growth / 100)

    cats = load("australia_categories")
    year, q = cats.amount_quarter.iloc[0].split("-Q")
    quarter = f"{['Mar', 'Jun', 'Sep', 'Dec'][int(q) - 1]} qtr {year}"
    cats = cats.rename(columns={"spending_change_pct": f"Dollars spent, {latest_month}",
                                "amount_bought_change_pct": f"Amount bought, {quarter}"})
    cats["category"] = cats.category.replace(SHORT_CATEGORIES)
    rank = cats[f"Dollars spent, {latest_month}"].rank(ascending=False, method="first").astype(int)
    cats = cats.assign(order=rank)
    cats = cats.melt(["category", "order"], [c for c in cats if c[:6] in ("Dollar", "Amount")], "measure", "change")
    out["australia_categories"] = cats.assign(
        change=cats.change / 100,
        highlight=cats.category.map({"Food": "Food"}).fillna("Other categories"))

    demo = read_mart("mart_household_demographics")[["household_id", "income_group", "age_band"]]
    people = (read_mart("household_scores").drop(columns=["tier", "price_sensitivity_score"])
              .merge(read_mart("household_segments"), on="household_id").merge(demo, on="household_id", how="left"))
    income = {"1 Under 35K": ("Under $35K", 1), "2 35K to 74K": ("$35K to $74K", 2),
              "3 75K to 124K": ("$75K to $124K", 3), "4 125K and over": ("$125K and over", 4)}
    out["households"] = pd.DataFrame({
        "household": people.household_id, "shopper_type": people.segment, "sensitivity_group": people.tier,
        "score": people.price_sensitivity_score.round(1),
        "discount_share": people.discount_spend_share.round(4), "home_brand_share": people.private_label_share.round(4),
        "trips_per_week": people.trips_per_active_week.round(2), "basket_value": people.avg_basket_value.round(2),
        "yearly_spend": people.spend.round(2),
        "income": [income[g][0] if isinstance(g, str) else "Not shared" for g in people.income_group],
        "income_order": [income[g][1] if isinstance(g, str) else 5 for g in people.income_group]})
    return out


# ---------------------------------------------------------------- workbook XML

CAPTIONS = {
    "group": "Sensitivity group", "extra_units": "Extra units at 10% off", "range_low": "Range low",
    "range_high": "Range high", "average_discount": "Average discount", "channel": "Channel",
    "extra_buying": "Extra buying when promoted", "segment": "Shopper type", "measure": "Measure", "share": "Share",
    "fact": "Fact", "display": "Value", "households_sent": "Households sent the campaign", "approach": "Approach",
    "redeemers_reached": "Redeemers reached", "auc": "AUC", "auc_low": "AUC range low", "auc_high": "AUC range high",
    "redeemed_in_top_10": "Redeemed in top 10%", "chosen": "Type", "month": "Month", "series": "Series",
    "growth": "Change from a year earlier", "category": "Category", "change": "Change from a year earlier",
    "highlight": "Highlight", "household": "Household", "shopper_type": "Shopper type",
    "sensitivity_group": "Sensitivity group", "score": "Price sensitivity score",
    "discount_share": "Share of spending on discount", "home_brand_share": "Share of spending on home brand",
    "trips_per_week": "Trips per week", "basket_value": "Average basket (US$)", "yearly_spend": "Yearly spend (US$)",
    "income": "Household income (US$)", "headline": "Headline", "value": "Figure", "note": "Note",
}
PERCENT = {"extra_units", "range_low", "range_high", "average_discount", "extra_buying", "share", "households_sent",
           "redeemers_reached", "redeemed_in_top_10", "discount_share", "home_brand_share"}
PERCENT_1 = {"growth", "change"}
COLOURS = {
    "price_response": ("group", TIER_COLOURS), "channel_response": ("group", TIER_COLOURS),
    "discount_shares": ("measure", {"Share of spending": GREY, "Share of discounts": BLUE}),
    "redeemers_reached": ("approach", {"Model": BLUE, "Past redeemers first": "#8f8d84", "Picking at random": "#d4d2c9"}),
    "model_results": ("chosen", {"Chosen model": BLUE, "Other approaches": GREY}),
    "australia_food": ("series", {"Food spending": BLUE, "Food prices": "#8f8d84"}),
    "australia_categories": ("highlight", {"Food": BLUE, "Other categories": GREY}),
    "households": ("shopper_type", SEGMENT_COLOURS),
}


def datatype(name: str, series: pd.Series) -> str:
    if name == "month":
        return "date"
    if name == "household":
        return "string"
    return {"i": "integer", "f": "real"}.get(series.dtype.kind, "string")


def column_xml(name: str, kind: str) -> str:
    number = kind in ("integer", "real")
    fmt = "p0%" if name in PERCENT else "p0.0%" if name in PERCENT_1 else ""
    fmt = f" default-format='{fmt}'" if fmt else ""
    caption = esc(CAPTIONS.get(name, name.replace("_", " ").capitalize()))
    if name == "households_sent":  # a position along the axis, not something to add up
        return f"<column caption='{caption}' datatype='{kind}'{fmt} name='[{name}]' role='dimension' type='quantitative' />"
    role, kind_type = ("measure", "quantitative") if number else ("dimension", "ordinal" if kind == "date" else "nominal")
    return f"<column caption='{caption}' datatype='{kind}'{fmt} name='[{name}]' role='{role}' type='{kind_type}' />"


def source_name(table: str) -> str:
    return f"federated.{table}"


def datasource_xml(table: str, df: pd.DataFrame) -> str:
    kinds = {c: datatype(c, df[c]) for c in df}
    raw = "".join(f"<column datatype='{k}' name='{c}' ordinal='{i}' />" for i, (c, k) in enumerate(kinds.items()))
    style = ""
    if table in COLOURS:
        name, palette = COLOURS[table]
        maps = "".join(f"<map to='{colour}'><bucket>&quot;{esc(v)}&quot;</bucket></map>" for v, colour in palette.items())
        style = (f"<style><style-rule element='mark'><encoding attr='color' field='[none:{name}:nk]' type='palette'>"
                 f"{maps}</encoding></style-rule></style>")
    instance = ""
    if table in COLOURS:
        name = COLOURS[table][0]
        instance = f"<column-instance column='[{name}]' derivation='None' name='[none:{name}:nk]' pivot='key' type='nominal' />"
    relation = (f"<relation connection='textscan.{table}' name='{table}.csv' table='[{table}#csv]' type='table'>"
                f"<columns character-set='UTF-8' header='yes' locale='en_US' separator=','>{raw}</columns></relation>")
    return f"""
    <datasource caption='{esc(table.replace("_", " ").capitalize())}' inline='true' name='{source_name(table)}' version='{VERSION}'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='{table}' name='textscan.{table}'>
            <connection class='textscan' directory='Data/pss' filename='{table}.csv' password='' server='' />
          </named-connection>
        </named-connections>
        {relation}
      </connection>
      <aliases enabled='yes' />
      {"".join(column_xml(c, k) for c, k in kinds.items())}
      {instance}
      <extract count='-1' enabled='true' units='records'>
        <connection access_mode='readonly' author-locale='en_US' class='hyper' dbname='{EXTRACTS}/{table}.hyper' default-settings='hyper' schema='Extract' sslmode='' tablename='Extract' username='tableau'>
          <relation name='Extract' table='[Extract].[Extract]' type='table' />
        </connection>
      </extract>
      <layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true' />
      {style}
    </datasource>"""


@dataclass
class Sheet:
    name: str
    title: str
    table: str
    rows: list[str]
    cols: list[str]
    mark: str
    colour: str | None = None
    label: str | None = None
    detail: list[str] = field(default_factory=list)
    tooltip: list[str] = field(default_factory=list)
    sorts: list[tuple[str, str]] = field(default_factory=list)      # (dimension, "sum:order ASC")
    filters: list[str] = field(default_factory=list)                # shared across sheets on the same table
    only: tuple[str, str] | None = None                             # single value filter: (field, value)
    hide_axis: list[str] = field(default_factory=list)
    hide_headers: list[str] = field(default_factory=list)
    big_number: bool = False
    aggregate: bool = True                                          # False: one mark per row (a scatter of households)
    axis_titles: dict[str, str] = field(default_factory=dict)       # field -> axis title


def parse(spec: str) -> tuple[str, str]:
    """'sum:x' is a summed measure, 'avg:x' an average, 'cnt:x' a count, 'tmn:x' a month,
    'axis:x' a continuous dimension, 'x' a plain dimension."""
    derivation, _, name = spec.rpartition(":")
    return derivation or "none", name


def instance_name(spec: str) -> str:
    d, name = parse(spec)
    return f"[{'none' if d == 'axis' else d}:{name}:{'nk' if d == 'none' else 'qk'}]"


def instance_xml(spec: str) -> str:
    d, name = parse(spec)
    long = {"none": "None", "sum": "Sum", "avg": "Avg", "cnt": "Count", "tmn": "Month-Trunc", "axis": "None"}[d]
    return (f"<column-instance column='[{name}]' derivation='{long}' name='{instance_name(spec)}' pivot='key' "
            f"type='{'nominal' if d == 'none' else 'quantitative'}' />")


def new_id(name: str) -> str:
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"pss/{name}")).upper() + "}"


def worksheet_xml(s: Sheet, df: pd.DataFrame) -> str:
    ds = source_name(s.table)
    ref = lambda spec: f"[{ds}].{instance_name(spec)}"  # noqa: E731
    used = [*s.rows, *s.cols, *s.detail, *s.tooltip, *s.filters, *[d for d, _ in s.sorts],
            *[u.split()[0] for _, u in s.sorts], *([s.colour] if s.colour else []), *([s.label] if s.label else []),
            *([s.only[0]] if s.only else [])]
    used = sorted(set(used))
    columns = "".join(column_xml(c, datatype(c, df[c])) for c in sorted({parse(u)[1] for u in used}))
    filters = ""
    for i, f in enumerate(s.filters):
        filters += (f"<filter class='categorical' column='{ref(f)}' filter-group='{i + 2}'>"
                    f"<groupfilter function='level-members' level='{instance_name(f)}' user:ui-enumeration='all' "
                    f"user:ui-marker='enumerate' /></filter>")
    if s.only:
        filters += (f"<filter class='categorical' column='{ref(s.only[0])}'><groupfilter function='member' "
                    f"level='{instance_name(s.only[0])}' member='&quot;{esc(s.only[1])}&quot;' user:ui-domain='relevant' "
                    f"user:ui-enumeration='inclusive' user:ui-marker='enumerate' /></filter>")
    sorts = "".join(f"<sort class='computed' column='{ref(d)}' direction='{u.split()[1]}' using='{ref(u.split()[0])}' />"
                    for d, u in s.sorts)
    sliced = [*s.filters, *([s.only[0]] if s.only else [])]
    slices = f"<slices>{''.join(f'<column>{ref(f)}</column>' for f in sliced)}</slices>" if sliced else ""
    encodings = "".join([
        f"<color column='{ref(s.colour)}' />" if s.colour else "",
        f"<text column='{ref(s.label)}' />" if s.label else "",
        *[f"<lod column='{ref(d)}' />" for d in s.detail], *[f"<tooltip column='{ref(t)}' />" for t in s.tooltip]])
    label = ""
    if s.big_number:
        label = ("<customized-label><formatted-text>"
                 f"<run bold='true' fontcolor='{INK}' fontsize='26'>&lt;{ref('value')}&gt;</run><run>&#10;</run>"
                 f"<run fontcolor='{SOFT}' fontsize='9'>&lt;{ref('note')}&gt;</run></formatted-text></customized-label>")
    marks = "".join(f"<format attr='{a}' value='{v}' />" for a, v in (
        ("mark-labels-show", "true" if s.label else "false"), ("mark-labels-cull", "false" if s.label else "true")))
    axis = "".join(f"<format attr='display' class='0' field='{ref(a)}' scope='{'rows' if a in s.rows else 'cols'}' "
                   "value='false' />" for a in s.hide_axis)
    header = "".join(f"<format attr='display' field='{ref(h)}' value='false' />" for h in s.hide_headers)
    axis += "".join(f"<format attr='title' class='0' field='{ref(a)}' scope='{'rows' if a in s.rows else 'cols'}' "
                    f"value='{esc(t)}' />" for a, t in s.axis_titles.items())
    style = (f"<style-rule element='axis'>{axis}</style-rule>" if axis else "") + \
            (f"<style-rule element='label'>{header}</style-rule>" if header else "") + \
            "<style-rule element='worksheet'><format attr='display-field-labels' scope='cols' value='false' />" \
            "<format attr='display-field-labels' scope='rows' value='false' /></style-rule>"
    shelf = lambda specs: "" if not specs else ref(specs[0]) if len(specs) == 1 else \
        "(" + " / ".join(ref(x) for x in specs) + ")"  # noqa: E731
    return f"""
    <worksheet name='{esc(s.name)}'>
      <layout-options><title><formatted-text><run bold='true' fontcolor='{INK}' fontsize='12'>{esc(s.title)}</run></formatted-text></title></layout-options>
      <table>
        <view>
          <datasources><datasource caption='{esc(s.table.replace("_", " ").capitalize())}' name='{ds}' /></datasources>
          <datasource-dependencies datasource='{ds}'>{columns}{"".join(instance_xml(u) for u in used)}</datasource-dependencies>
          {filters}{sorts}{slices}
          <aggregation value='{"true" if s.aggregate else "false"}' />
        </view>
        <style>{style}</style>
        <panes><pane selection-relaxation-option='selection-relaxation-allow'>
          <view><breakdown value='auto' /></view>
          <mark class='{s.mark}' />
          <encodings>{encodings}</encodings>
          {label}
          <style><style-rule element='mark'>{marks}</style-rule></style>
        </pane></panes>
        <rows>{shelf(s.rows)}</rows>
        <cols>{shelf(s.cols)}</cols>
      </table>
      <simple-id uuid='{new_id(s.name)}' />
    </worksheet>"""


SHEETS = [
    Sheet("Headline numbers", "The findings in four numbers", "headlines", [], ["headline"], "Text", label="value",
          detail=["note"], sorts=[("headline", "sum:order ASC")], big_number=True),
    Sheet("Price response", "Extra units bought when a product is 10% cheaper", "price_response", ["group"],
          ["sum:extra_units"], "Bar", "group", "sum:extra_units", sorts=[("group", "sum:order ASC")],
          tooltip=["sum:range_low", "sum:range_high", "sum:average_discount"], hide_axis=["sum:extra_units"]),
    Sheet("Promotion channel", "Extra buying when a usual product is promoted", "channel_response",
          ["sum:extra_buying"], ["channel", "group"], "Bar", "group", "sum:extra_buying",
          sorts=[("channel", "sum:channel_order ASC"), ("group", "sum:group_order ASC")],
          tooltip=["sum:range_low", "sum:range_high"], hide_axis=["sum:extra_buying"], hide_headers=["group"]),
    Sheet("Discounts and spending", "Share of discounts against share of spending", "discount_shares",
          ["segment", "measure"], ["sum:share"], "Bar", "measure", "sum:share",
          sorts=[("segment", "sum:order ASC")], hide_axis=["sum:share"],
          hide_headers=["measure"]),
    Sheet("Shopper types", "Five kinds of shopper", "segment_facts", ["segment"], ["fact"], "Text", label="display",
          sorts=[("segment", "sum:segment_order ASC"), ("fact", "sum:fact_order ASC")]),
    Sheet("Households by type", "Number of households", "households", ["shopper_type"], ["cnt:household"], "Bar",
          "shopper_type", "cnt:household", sorts=[("shopper_type", "avg:score DESC")], hide_axis=["cnt:household"],
          filters=["shopper_type", "sensitivity_group", "income"]),
    Sheet("Average score by income", "Average price sensitivity score by income", "households", ["income"],
          ["avg:score"], "Bar", None, "avg:score", sorts=[("income", "avg:income_order ASC")], hide_axis=["avg:score"],
          tooltip=["cnt:household"], filters=["shopper_type", "sensitivity_group", "income"]),
    Sheet("Every household", "Each dot is one household", "households", ["axis:home_brand_share"],
          ["axis:discount_share"], "Circle", "shopper_type",
          filters=["shopper_type", "sensitivity_group", "income"], aggregate=False),  # extra tooltip fields came up invalid in Tableau
    Sheet("Redeemers reached", "Share of redeemers reached, best prospects first", "redeemers_reached",
          ["sum:redeemers_reached"], ["axis:households_sent"], "Line", "approach"),
    Sheet("Model comparison", "Share of the top 10% who redeemed, by approach", "model_results", ["approach"],
          ["sum:redeemed_in_top_10"], "Bar", "chosen", "sum:redeemed_in_top_10", sorts=[("approach", "sum:order ASC")],
          tooltip=["sum:auc", "sum:auc_low", "sum:auc_high"], hide_axis=["sum:redeemed_in_top_10"]),
    Sheet("Food spending and prices", "Food spending growth has fallen to the pace of food prices", "australia_food",
          ["sum:growth"], ["tmn:month"], "Line", "series", axis_titles={"tmn:month": "Month"}),
    Sheet("Spending by category", "Change from a year earlier by category, largest dollar rise first",
          "australia_categories", ["category"], ["measure", "sum:change"], "Bar", "highlight", "sum:change",
          sorts=[("category", "avg:order ASC")], hide_axis=["sum:change"]),
]


# ---------------------------------------------------------------- dashboards


class Zones:
    """Nested rows and columns. Tableau stores positions in units of 1/100,000 of the dashboard."""

    def __init__(self, width: int, height: int):
        self.width, self.height, self.next_id = width, height, 2

    def unit(self, px: float, across: bool) -> int:
        return round(px / (self.width if across else self.height) * 100_000)

    def zone(self, x, y, w, h, attrs: str, body: str = "", pad: int = 8, fixed: int | None = None) -> str:
        self.next_id += 1
        fix = f" fixed-size='{fixed}' is-fixed='true'" if fixed else ""
        style = ("<zone-style><format attr='border-style' value='none' /><format attr='border-width' value='0' />"
                 f"<format attr='margin' value='{pad}' /></zone-style>")
        return (f"<zone h='{self.unit(h, False)}' id='{self.next_id}' w='{self.unit(w, True)}' "
                f"x='{self.unit(x, True)}' y='{self.unit(y, False)}'{fix} {attrs}>{body}{style}</zone>")


def text(runs: list[tuple[str, int, bool, str]]) -> str:
    body = "".join(f"<run{' bold=' + chr(39) + 'true' + chr(39) if bold else ''} fontcolor='{colour}' "
                   f"fontsize='{size}'>{esc(words)}</run>" for words, size, bold, colour in runs)
    return f"<formatted-text>{body}</formatted-text>"


WIDTH = 1000  # fits a laptop browser window on Tableau Public
NOTE = ("Shopper data: The Complete Journey, one US supermarket chain, 2017. Patterns to test in Australia, "
        "not measurements of Australian shoppers.")
ABS_NOTE = ("Source: Australian Bureau of Statistics, Monthly Household Spending Indicator and Consumer Price Index. "
            "Food prices include takeaway and restaurant meals, food spending does not.")


def leaf(sheet: str) -> tuple:
    return ("sheet", sheet)


def control(kind: str, sheet: str, name: str) -> tuple:
    return (kind, sheet, name)


HEIGHT = 950  # one height for every dashboard: Tableau Public shows all tabs in a frame of one size

DASHBOARDS = [
    ("Who responds", HEIGHT, "Who responds to supermarket specials",
     "The most price-sensitive third of households responds almost three times as much to a lower price.", NOTE, [
         (130, [(1.0, leaf("Headline numbers"))]),
         (220, [(0.44, leaf("Price response")), (0.42, leaf("Promotion channel")),
                (0.14, ("controls", [("color", "Promotion channel", "group")]))]),
         (250, [(0.84, leaf("Discounts and spending")),
                (0.16, ("controls", [("color", "Discounts and spending", "measure")]))]),
         (200, [(1.0, leaf("Shopper types"))])]),
    ("Explore the households", HEIGHT, "Explore the households",
     "Use the filters on the right to compare shopper types, sensitivity groups and incomes. "
     "Select a bar to highlight its households.", NOTE, [
         (800, [(0.38, ("stack", ["Households by type", "Average score by income"])),
                (0.44, leaf("Every household")),
                (0.18, ("controls", [("filter", "Households by type", "shopper_type"),
                                     ("filter", "Households by type", "sensitivity_group"),
                                     ("filter", "Households by type", "income")]))])]),
    ("Predict coupon use", HEIGHT, "Coupon use can be predicted before a campaign goes out",
     "Tested on seven campaigns, October to December, that the model had never seen.", NOTE, [
         (800, [(0.46, leaf("Redeemers reached")), (0.14, ("controls", [("color", "Redeemers reached", "approach")])),
                (0.40, leaf("Model comparison"))])]),
    ("Australia", HEIGHT, "What is changing in Australia",
     "Change from a year earlier. Amount bought removes the effect of price changes.", ABS_NOTE, [
         (370, [(0.84, leaf("Food spending and prices")),
                (0.16, ("controls", [("color", "Food spending and prices", "series")]))]),
         (430, [(1.0, leaf("Spending by category"))])]),
]


def sheets_in(rows: list) -> list[str]:
    found = []
    for _, cells in rows:
        for _, cell in cells:
            if cell[0] == "sheet":
                found.append(cell[1])
            elif cell[0] == "stack":
                found.extend(cell[1])
    return found


def dashboard_xml(name: str, height: int, title: str, subtitle: str, note: str, rows: list) -> str:
    z = Zones(WIDTH, height)
    table_of = {s.name: s.table for s in SHEETS}

    def control_attrs(kind: str, sheet: str, column: str) -> str:
        param = f"[{source_name(table_of[sheet])}].[none:{column}:nk]"
        if kind == "filter":
            return f"mode='checkdropdown' name='{esc(sheet)}' param='{param}' type-v2='filter'"
        return f"name='{esc(sheet)}' pane-specification-id='0' param='{param}' type-v2='color'"

    blocks = [z.zone(0, 0, WIDTH, 76, "type-v2='text'", text([
        (title + "\n", 20, True, INK), (subtitle, 11, False, SOFT)]), fixed=76)]
    y = 76
    for row_height, cells in rows:
        x, inner = 0.0, ""
        for share, cell in cells:
            w = share * WIDTH
            if cell[0] == "sheet":
                inner += z.zone(x, y, w, row_height, f"name='{esc(cell[1])}'")
            elif cell[0] == "stack":
                each = row_height / len(cell[1])
                parts = "".join(z.zone(x, y + i * each, w, each, f"name='{esc(n)}'") for i, n in enumerate(cell[1]))
                inner += z.zone(x, y, w, row_height, "param='vert' type-v2='layout-flow'", parts, pad=0)
            elif cell[0] == "controls":
                each = row_height / len(cell[1])
                parts = "".join(z.zone(x, y + i * each, w, each, control_attrs(*c)) for i, c in enumerate(cell[1]))
                inner += z.zone(x, y, w, row_height, "param='vert' type-v2='layout-flow'", parts, pad=0)
            else:
                inner += z.zone(x, y, w, row_height, control_attrs(*cell))
            x += w
        blocks.append(z.zone(0, y, WIDTH, row_height, "param='horz' type-v2='layout-flow'", inner, pad=0,
                             fixed=row_height if row_height <= 150 else None))
        y += row_height
    blocks.append(z.zone(0, y, WIDTH, height - y, "type-v2='text'", text([(note, 9, False, SOFT)]), fixed=height - y))
    column = z.zone(0, 0, WIDTH, height, "param='vert' type-v2='layout-flow'", "".join(blocks), pad=0)
    root = z.zone(0, 0, WIDTH, height, "type-v2='layout-basic'", column, pad=0)
    used = sorted({table_of[s] for s in sheets_in(rows)})
    sources = "".join(f"<datasource caption='{esc(t.replace('_', ' ').capitalize())}' name='{source_name(t)}' />" for t in used)
    controls = {(c[1], c[2]) for _, cells in rows for _, cell in cells
                for c in (cell[1] if cell[0] == "controls" else [cell]) if c[0] in ("color", "filter")}
    deps = ""
    for t in used:
        names = sorted({col for sheet, col in controls if table_of[sheet] == t})
        if names:
            deps += (f"<datasource-dependencies datasource='{source_name(t)}'>"
                     + "".join(column_xml(n, "string") for n in names) + "".join(instance_xml(n) for n in names)
                     + "</datasource-dependencies>")
    return f"""
    <dashboard name='{esc(name)}'>
      <style><style-rule element='table'><format attr='background-color' value='#ffffff' /></style-rule></style>
      <size maxheight='{height}' maxwidth='{WIDTH}' minheight='{height}' minwidth='{WIDTH}' sizing-mode='fixed' />
      <datasources>{sources}</datasources>{deps}
      <zones>{root}</zones>
      <simple-id uuid='{new_id("dashboard/" + name)}' />
    </dashboard>"""


def window_xml() -> str:
    cards = ("<cards><edge name='left'><strip size='160'><card type='pages' /><card type='filters' /><card type='marks' />"
             "</strip></edge><edge name='top'><strip size='2147483647'><card type='columns' /></strip>"
             "<strip size='2147483647'><card type='rows' /></strip><strip size='31'><card type='title' /></strip></edge></cards>")
    boards = ""
    for name, _, _, _, _, rows in DASHBOARDS:
        views = "".join(f"<viewpoint name='{esc(s)}'><zoom type='entire-view' /></viewpoint>" for s in sheets_in(rows))
        boards += (f"<window class='dashboard' maximized='true' name='{esc(name)}'><viewpoints>{views}</viewpoints>"
                   f"<active id='-1' /><device-preview visible='false' /><simple-id uuid='{new_id('window/' + name)}' />"
                   "</window>")
    # hidden sheet windows first and the dashboards last, so the workbook opens on a dashboard
    sheets = "".join(f"<window class='worksheet' hidden='true' maximized='true' name='{esc(s.name)}'>{cards}"
                     f"<simple-id uuid='{new_id('window/' + s.name)}' /></window>" for s in SHEETS)
    return sheets + boards


def workbook_xml(data: dict[str, pd.DataFrame]) -> str:
    highlight = ("<action caption='Highlight a shopper type' name='[Action1]'>"
                 "<activation auto-clear='true' type='on-select' />"
                 "<source dashboard='Explore the households' type='sheet' worksheet='Households by type' />"
                 "<command command='tsc:brush'><param name='field-captions' value='Shopper type' />"
                 "<param name='target' value='Explore the households' /></command></action>")
    return f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='{VERSION}' source-build='{SOURCE_BUILD}' source-platform='win' version='{VERSION}' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <document-format-change-manifest>
    <_.fcp.MarkAnimation.true...MarkAnimation />
    <SheetIdentifierTracking />
    <WindowsPersistSimpleIdentifiers />
  </document-format-change-manifest>
  <preferences><preference name='ui.encoding.shelf.height' value='24' /><preference name='ui.shelf.height' value='26' /></preferences>
  <datasources>{"".join(datasource_xml(t, df) for t, df in data.items())}
  </datasources>
  <actions>{highlight}</actions>
  <worksheets>{"".join(worksheet_xml(s, data[s.table]) for s in SHEETS)}
  </worksheets>
  <dashboards>{"".join(dashboard_xml(*d) for d in DASHBOARDS)}
  </dashboards>
  <windows source-height='30'>{window_xml()}</windows>
</workbook>
"""


def write_hyper(df: pd.DataFrame, path) -> int:
    """Copy one table into a Hyper extract (table Extract.Extract) with the workbook's column types."""
    from tableauhyperapi import (
        Connection,
        CreateMode,
        HyperProcess,
        Inserter,
        Nullability,
        SqlType,
        TableDefinition,
        TableName,
        Telemetry,
    )

    sql = {"integer": SqlType.big_int(), "real": SqlType.double(), "string": SqlType.text(), "date": SqlType.date()}
    kinds = {c: datatype(c, df[c]) for c in df}
    table = TableDefinition(TableName("Extract", "Extract"),
                            [TableDefinition.Column(c, sql[k], Nullability.NULLABLE) for c, k in kinds.items()])
    rows = []
    for record in df.itertuples(index=False):
        row = []
        for value, kind in zip(record, kinds.values(), strict=True):
            if pd.isna(value):
                row.append(None)
            elif kind == "date":
                row.append(pd.Timestamp(value).date())
            elif kind == "integer":
                row.append(int(value))
            elif kind == "real":
                row.append(float(value))
            else:
                row.append(str(value))
        rows.append(row)
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_config": ""}) as hyper, \
            Connection(hyper.endpoint, str(path), CreateMode.CREATE_AND_REPLACE) as conn:
        conn.catalog.create_schema("Extract")
        conn.catalog.create_table(table)
        with Inserter(conn, table) as inserter:
            inserter.add_rows(rows)
            inserter.execute()
        return conn.execute_scalar_query("SELECT COUNT(*) FROM \"Extract\".\"Extract\"")


def run() -> None:
    data = tables()
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT / WORKBOOK, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("price_sensitive_shoppers.twb", workbook_xml(data))
        for name, df in data.items():
            path = OUT / "data" / f"{name}.csv"
            df.to_csv(path, index=False)
            z.write(path, f"Data/pss/{name}.csv")
        with tempfile.TemporaryDirectory() as tmp:
            for name, df in data.items():
                hyper = f"{tmp}/{name}.hyper"
                if write_hyper(df, hyper) != len(df):
                    raise RuntimeError(f"the {name} extract does not hold all {len(df)} rows")
                z.write(hyper, f"{EXTRACTS}/{name}.hyper")
    log.info("%s: %s sheets, %s dashboards", WORKBOOK, len(SHEETS), len(DASHBOARDS))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
