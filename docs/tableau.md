# Tableau dashboard

`tableau/price_sensitive_shoppers.twbx` holds four dashboards and the data behind them. It opens in Tableau Desktop 2023.3 or later and in the free Tableau Desktop Public Edition. Each table is packaged twice: as a CSV, the source, and as a Hyper extract in `Data/Extracts`, which is what the workbook reads, because Tableau Public only opens workbooks built on extracts.

| Dashboard | What it answers |
| --- | --- |
| Who responds | How strongly each group reacts to price and promotion, and who the discounts reach |
| Explore the households | 2,149 households, with filters for shopper type, sensitivity group and income |
| Predict coupon use | How many redeemers the model reaches, against simpler rules |
| Australia | Food spending against food prices, and change by category |

## Publish it

1. Open the `.twbx` file and look through all four dashboards.
2. Choose **File > Save to Tableau Public As** and sign in.
3. Turn on **Show sheets as tabs** so readers can move between the dashboards.
4. Put the link in the README.

The dashboards are 1,000 pixels wide so they fit a laptop browser window. The worksheets are hidden, so the tabs show only the four dashboards.

Everything on Tableau Public can be seen and downloaded by anyone. That is fine here: the data is public, and households are identified only by the number in the original dataset.

## Rebuild it

`python -m pss.tableau` writes the workbook from the latest results. It overwrites the file, so save your own design changes under another name.

The workbook is written in the 2023.3 workbook format (version 18.1), which newer versions of Tableau open and upgrade. An earlier build used the 2026.1 format, which [Tableau's published schema](https://github.com/tableau/tableau-document-schemas) accepted but Tableau Public refused to load, so the format was moved back. `tests/test_tableau.py` checks that every field, colour, data file and extract in it matches, and that the workbook has what Tableau Public needs to open it.

## If a sheet needs rebuilding by hand

| Sheet | Data file | Columns | Rows | Colour |
| --- | --- | --- | --- | --- |
| Price response | `price_response` | Extra units at 10% off | Sensitivity group | Sensitivity group |
| Promotion channel | `channel_response` | Channel, Sensitivity group | Extra buying when promoted | Sensitivity group |
| Discounts and spending | `discount_shares` | Share | Shopper type, Measure | Measure |
| Shopper types | `segment_facts` | Fact | Shopper type | none, Value on Label |
| Households by type | `households` | Count of Household | Shopper type | Shopper type |
| Average score by income | `households` | Average of Price sensitivity score | Household income | none |
| Every household | `households` | Share of spending on discount | Share of spending on home brand | Shopper type, with Analysis > Aggregate Measures turned off |
| Redeemers reached | `redeemers_reached` | Households sent the campaign (continuous) | Redeemers reached | Approach |
| Model comparison | `model_results` | Redeemed in top 10% | Approach | Type |
| Food spending and prices | `australia_food` | Month | Change from a year earlier | Series |
| Spending by category | `australia_categories` | Measure, Change from a year earlier | Category, sorted by Order | Highlight |
