# Methodology

Each decision below says what was done, why, and what would change the answer.

## 1. Cleaning

- **Grocery only.** Fuel, the miscellaneous department (mostly fuel and coupon adjustments) and store-supply lines are removed. Grocery sales come to US$4.19m of the US$4.60m raw total.
- **Zero-quantity lines are dropped.** They record a coupon being scanned, not a purchase.
- **Shelf price** = `sales_value + retail_disc + coupon_match_disc`. The retailer is repaid for manufacturer coupons, so `coupon_disc` is not added.
- **Displays** exclude code `A` (in-shelf), which is the product's normal position.
- **4,836 lines have no product record.** They hold US$173 of sales. A dbt test warns at that count and fails above it.

## 2. Price sensitivity score

Four signals per household, for the 2,149 households with at least 10 trips over at least 8 weeks:

| Signal | How it is measured |
| --- | --- |
| Discount share | Share of spend on items with a loyalty or coupon discount |
| Promotion response | Purchases of usual products while promoted, divided by the number expected from the household's own usual rate |
| Coupon redemption | Share of campaigns received where at least one coupon was redeemed |
| Private label share | Share of spend on private label products |

Each is turned into a percentile rank and the ranks are averaged with equal weight.

- **Why ranks?** The signals have different units and long tails. Ranks stop a few extreme households from setting the scale.
- **Why equal weights?** There is no outcome in the data that says what the "right" weights are. Equal weights are easy to explain and hard to over-tune.
- **Trips and basket size are not in the score.** The proposal listed them with the signals. They describe how someone shops, not how they react to price, so they are used for the segments instead.
- **Missing coupons.** 28% of scored households were never sent a campaign. Their score uses the other three signals. Leaving coupons out for everyone gives almost the same ranking (correlation 0.97).
- **Promotion response is steadied.** Five purchases are added to both the actual and expected counts, which pulls households with little evidence towards "no response".

## 3. Does the score measure anything real?

A score built from discounts will always say discount buyers are sensitive. So it was tested on behaviour it had not seen.

1. Scores were built from weeks 1 to 26 only, using the three signals available in both halves.
2. Households were split into thirds.
3. In weeks 27 to 53, each third's response to price was estimated with a Poisson regression of units on log price, with product and week effects, for the 500 best-selling products (about 440 had enough weeks).

**Avoiding a trap.** If a group's own purchases set the average price, buying on special lowers that price and fakes a response. So the price used for each group is the price the *other* groups paid. This lowered every estimate, and the gap between groups held.

| Group | Elasticity | 95% range | Extra units at 10% off |
| --- | --- | --- | --- |
| Least sensitive | -1.05 | -1.22 to -0.84 | 12% |
| Middle | -1.66 | -1.84 to -1.43 | 19% |
| Most sensitive | -2.72 | -3.08 to -2.32 | 33% |

Ranges come from resampling products 200 times. Scores from the two halves correlate at 0.73.

These estimates combine price with the promotion around it, since lower prices often came with a mailer or display. They may also include stocking up.

## 4. Household traits

A linear regression of the score on income, age, children, number of adults, trips and basket size, for the 801 households with demographics, with robust standard errors and Holm-adjusted p-values. Income is the clear effect. Demographics alone explain 9% of the variation (6% after adjusting for the number of variables).

Households with demographics spend far more (median US$2,409 against US$900), so these results describe regular shoppers best.

## 5. Segments

k-means on five standardised features: discount share, promotion response, private label share, trips per week and basket value. Skewed features are logged and extremes are trimmed at the 1st and 99th percentiles.

**Why five?** Refitting on random 80% samples gives stable groups up to five (0.91 agreement) and not at six (0.69). Silhouette scores are low for every choice (0.18 at five), which means the types shade into each other. They are a planning aid, not natural classes.

The elasticities shown for segments are descriptive, because segments use the full year of behaviour.

## 6. Coupon response model

**Question:** will this household redeem at least one coupon from this campaign?

- **One row** per household and campaign received. Every feature stops the day before the campaign starts, and a dbt test checks it.
- **Split by time.** Training uses 14 campaigns that started from February and finished before 1 October. Testing uses 7 that started after. Campaigns that straddle the date are left out, along with one seen for only four days and the three before February, which have too little history.
- **Tuning** uses three forward-looking folds inside the training period, scored on average precision. The test campaigns were not used to choose the model.

| Approach | ROC AUC | Redeemed in top 10% |
| --- | --- | --- |
| **Logistic regression (chosen)** | 0.836 (0.809 to 0.863) | 59% |
| Gradient boosted trees (LightGBM) | 0.826 (0.798 to 0.852) | 55% |
| Rule: past redeemers, then spend | 0.737 (0.701 to 0.772) | 43% |
| Rule: biggest spenders | 0.574 (0.536 to 0.612) | 15% |

Overall, 13.1% of test offers were redeemed. Ranges come from resampling households, since one household can receive several campaigns. Within single campaigns the chosen model scores 0.840, so it is not just learning that some campaign types are redeemed more.

**What it cannot say.** The model predicts who redeems, not who buys more because of the coupon. Type A campaigns chose coupons from each household's past purchases, so some redeemers would have bought anyway. Measuring that needs a randomly held-back group.

## 7. Australian data

Monthly Household Spending Indicator (`HSI_M`, `HSI_Q`) and Consumer Price Index (`CPI`) from the ABS Data API, October 2026 release. The API needs no key.

- Food *prices* include meals out and takeaway. Food *spending* does not. The comparison between them is approximate.
- The US and Australian data are never joined.
- `data/abs_snapshot` holds a dated copy. The pipeline falls back to it if the API is down and logs a warning. A test checks that growth worked out from the dollar series matches the growth the ABS publishes.
