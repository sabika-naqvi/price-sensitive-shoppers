# Price-sensitive shoppers

**Which grocery shoppers are most price sensitive, and how should supermarkets target specials to them?**

![The most sensitive third buys about 33% more when a product is 10% cheaper, against 12% for the least sensitive third](reports/figures/price_response.png)

This project scores 2,149 households on how they respond to price, checks that score on months it has not seen, groups shoppers into five types, and predicts who will redeem a coupon before a campaign goes out. Australian spending and price data from the ABS shows where the findings matter locally.

## Links

- **Interactive dashboard:** [add Tableau Public link]
- **Market research report:** [add report link]
- **LinkedIn post:** [add post link]

## What it found

| Finding | Evidence |
| --- | --- |
| Price sensitivity is a stable habit | Scores from January to June predict price response in July to December: 33% more units at 10% off for the top third, 12% for the bottom third |
| Many discounts go to people who respond weakly | The least sensitive third received 23% of discount dollars |
| Behaviour says more than demographics | Income, age, household size and children explain 9% of the differences |
| One price-sensitive group is missed | Home brand savers respond to price, but only 9% redeemed a coupon |
| Coupon use is predictable | The top 10% ranked by the model redeemed at 59%, against 13% overall (ROC AUC 0.836 on unseen campaigns) |
| Growth in Australian food spending has slowed | Up 3.4% in the year to October 2026, level with food prices at 3.5% |

![The model reaches 45% of redeemers by sending to the top 10% of households](reports/figures/redeemers_reached.png)

**Read this first:** the household data is from one US retailer in 2017. The findings are patterns to test in Australia, not measurements of Australian shoppers. They show what goes together, not proof of cause.

## How it works

```mermaid
flowchart LR
  A[The Complete Journey<br/>1.47m purchase lines] --> R[Raw files<br/>Parquet]
  B[ABS Data API<br/>spending and prices] --> R
  R --> W[(Warehouse<br/>DuckDB or BigQuery)]
  W --> D[dbt<br/>staging, intermediate, marts, tests]
  D --> S[Score and segments]
  D --> M[Coupon response model]
  S --> O[Tableau dashboard<br/>and report]
  M --> O
  D --> O
```

| Folder | What is in it |
| --- | --- |
| `src/pss` | Extract, load, scoring, segments, response model, exports |
| `dbt` | SQL models with tests, for DuckDB and BigQuery |
| `notebooks` | A walk through the data and the results |
| `tests` | Unit tests, including a check that the price model recovers a known answer |
| `reports` | Every published number as JSON and CSV, plus charts |
| `tableau` | The dashboard as a packaged Tableau workbook, with its data |
| `docs` | [Methodology](docs/methodology.md), [Google Cloud setup](docs/google_cloud.md), [Tableau dashboard](docs/tableau.md) |

## Run it

Needs Python 3.13. No account, key or payment. The full run takes a few minutes.

```bash
git clone <this repo> && cd price-sensitive-shoppers
python -m venv .venv && source .venv/bin/activate
make setup
make all
```

For BigQuery, see [docs/google_cloud.md](docs/google_cloud.md).

## Automation

- **CI** runs linting, tests and the whole pipeline on every push.
- **Monthly refresh** pulls the latest ABS release on the 8th, rebuilds and tests the Australian tables, and commits the result. If anything fails it opens an issue.

## Limits

- US data from 2017. Australian shoppers, stores and loyalty programs differ.
- Low prices often come with a mailer or display, so price and promotion effects are combined.
- Only 801 of 2,469 households shared demographics, and they spend more than the rest.
- The coupon model predicts who redeems, not who buys more because of the coupon.
- Targeting can steer deals away from people who need them. The recommendations favour keeping low prices for lower-income and home brand households.

## Data and licence

- **The Complete Journey**, 84.51°, through the [completejourney](https://github.com/bradleyboehmke/completejourney) package (CC0).
- **ABS** [Monthly Household Spending Indicator](https://www.abs.gov.au/statistics/economy/finance/monthly-household-spending-indicator/oct-2026) and [Consumer Price Index](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release), Australian Bureau of Statistics (CC BY 4.0).
- Code: MIT.

Independent work by Sabika Naqvi using public data only. It does not use data from, or speak for, any employer.
