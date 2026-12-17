# Tableau dashboard

`tableau/price_sensitive_shoppers.twbx` holds four dashboards and the data behind them. It opens in Tableau Desktop or the free Tableau Desktop Public Edition, version 2026.1 or later.

| Dashboard | What it answers |
| --- | --- |
| Who responds | How strongly each group reacts to price and promotion, and who the discounts reach |
| Explore the households | 2,149 households, with filters for shopper type, sensitivity group and income |
| Predict coupon use | How many redeemers the model reaches, against simpler rules |
| Australia | Food spending against food prices, and change by category |

## Publish it

1. Open the `.twbx` file and look through all four dashboards.
2. Choose **File > Save to Tableau Public As** and sign in. If Tableau asks for an extract, accept.
3. Turn on **Show sheets as tabs** so readers can move between the dashboards.
4. Put the link in the README.

Everything on Tableau Public can be seen and downloaded by anyone. That is fine here: the data is public, and households are identified only by the number in the original dataset.

## Rebuild it

`python -m pss.tableau` writes the workbook from the latest results. It overwrites the file, so save your own design changes under another name.

The workbook is written to [Tableau's published workbook schema](https://github.com/tableau/tableau-document-schemas) and validated against version 2026.1. `tests/test_tableau.py` checks that every field, colour and data file in it matches.

## If a sheet needs rebuilding by hand

| Sheet | Data file | Columns | Rows | Colour |
| --- | --- | --- | --- | --- |
| Price response | `price_response` | Extra units at 10% off | Sensitivity group | Sensitivity group |
| Promotion channel | `channel_response` | Channel, Sensitivity group | Extra buying when promoted | Sensitivity group |
| Discounts and spending | `discount_shares` | Share | Shopper type, Measure | Measure |
| Shopper types | `segment_facts` | Fact | Shopper type | none, Value on Label |
| Households by type | `households` | Count of Household | Shopper type | Shopper type |
| Average score by income | `households` | Average of Price sensitivity score | Household income | none |
| Every household | `households` | Share of spending on discount | Share of spending on home brand | Shopper type, Household on Detail |
| Redeemers reached | `redeemers_reached` | Households sent the campaign (continuous) | Redeemers reached | Approach |
| Model comparison | `model_results` | Redeemed in top 10% | Approach | Type |
| Food spending and prices | `australia_food` | Month | Change from a year earlier | Series |
| Spending by category | `australia_categories` | Change from a year earlier | Category | Highlight, with Measure as a filter |
