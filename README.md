# Nepal Import Supply Chain Resilience

How dependent is Nepal on a few supplier countries, and what could happen if one of
them stops supplying?

**Tools:** MySQL, Python, pandas, scikit-learn, Plotly, Streamlit

## Data
Khatiwada, Bishal (2026), *Harmonised Nepal Customs Trade Records, FY 2071/72-2082/83
(2014-2026)*, Mendeley Data, V1, https://doi.org/10.17632/89cjvbr8hx.1 (CC BY 4.0).
It is compiled from the yearly Foreign Trade Statistics of the Department of Customs,
Government of Nepal. Values are in thousand Nepali rupees.

## Set up
1. Download the dataset and put `nepal_fts_records.csv.gz` in the `data` folder. Do not unzip it.
2. Start MySQL 8 or MariaDB 10.4+ (in XAMPP, press Start next to MySQL).
3. Run `pip install -r requirements.txt`
4. If your MySQL has a password, copy `.env.example` to `.env` and enter it there.

## Run
```
python run_all.py                    # all parts, in order
python -m streamlit run app.py       # dashboard
python -m pytest                     # tests
```
The loader prints yearly import totals. **Compare them with the official totals first.**
If it cannot find a column, add the file's real column name to `config/columns.json`.

## What each part does
| File | Question |
|---|---|
| `src/load_data.py`, `sql/01_schema.sql` | Is the file complete, and does MySQL match it? |
| `sql/02_analysis.sql` | What does Nepal import, from where, and how dependent is it? |
| `src/predict.py` | Which product groups will fall by 30% or more next year? |
| `src/disruption.py` | If a country stops, how much could current suppliers cover? |
| `src/improvements.py` | Which actions do the numbers support? |
| `app.py` | Dashboard where you can change the assumptions |

**Prediction.** Features use only the current and earlier years. Older years train the
models, the second newest year picks the model and threshold, and the newest year gives
the final scores. Both models are compared with guessing and with a simple rule.

**Disruption.** Only countries that already sell the same 8-digit product to Nepal can
help, and only up to the assumed spare capacity.

**Reality check.** The project also measures what happened in 2072/73, the year of the
2015 border disruption: how much of the fall in imports from India was matched by
increases from other countries.

## Results
From running the project on the real data. Values are nominal, in billion rupees (bn).

**Dependence, 2082/83**
- Imports were Rs 2,096 bn. India supplied 57.7% and China 20.3%.
- India's share was 64.6% in 2071/72, and China's was 12.6%, so China has grown.
- 560 of 1,156 product groups get at least 80% of their imports from one country. They
  make up 48.1% of import value.

**If India stopped supplying for a year** (other suppliers can sell 25% more)
- Imports worth Rs 1,211 bn would be affected. Current suppliers could cover 7.0% of it.
- Even if they could sell twice as much, they could cover only 17.4%.
- 736 products, worth Rs 416 bn, had no other named supplier country. Diesel, petrol and
  LPG are the largest.
- For China, the figures are Rs 425 bn affected and 23.1% covered.

**What happened in 2072/73**
- Imports from India fell in 469 of 1,139 product groups. Increases from other countries
  matched 19% of the lost value.
- Diesel from India fell 40.0% in value but 11.3% in quantity, so a large part of the
  fall in value was price. For LPG the falls were 37.8% and 17.2%.

**Predicting sharp falls** (test year 2082/83, 82 of 923 groups fell)

| Model | Precision | Recall | F1 | PR-AUC |
|---|---|---|---|---|
| Logistic regression | 0.278 | 0.366 | 0.316 | 0.285 |
| Gradient boosting (chosen on the check year) | 0.164 | 0.793 | 0.271 | 0.264 |
| Guessing | | | | 0.089 |
| Simple rule | | | | 0.097 |

Both models beat the baselines, but about 5 of every 6 gradient boosting alerts were
false. It can help choose what to look at first. It is not reliable enough to act on alone.

## Assumptions
These are in `config/assumptions.json`. They were chosen for this project and are not in the data.
- Other suppliers can sell 25% more. The output also shows 10%, 50% and 100%.
- In a border closure, half of the goods from other countries are also stuck. The partner
  data does not show which border or route the goods used.
- A disruption lasts a full year.
- "Sharp fall" means 30% or more. Groups under Rs 1 crore are left out of the prediction.

## Limitations
- The data is yearly, so it cannot show delays of days or weeks, or shortages in a shop.
- Values are in rupees and not adjusted for inflation or exchange rates. A change can come
  from price, not quantity.
- Customs records miss informal trade across the open border.
- The source has no country detail for 2075/76. That year is used for totals only.
- Product codes change between HS versions. Trends use 4-digit groups of the dataset's
  HS 2022 codes, but some apparent falls may still come from code changes.
- "Not specified" and similar partners stay in the totals but never count as backup suppliers.
- The prediction has only about ten years to learn from and one test year.
- Coverage ignores price, quality, transport time and contracts.
- Rows marked suspect by the source are kept. `quality_flags` shows how much value they hold.
- 2072/73 also included the effects of the 2015 earthquake, so it does not prove cause.
- `tests/simulated_data.py` makes fake rows to test the code. Never report results from it.
