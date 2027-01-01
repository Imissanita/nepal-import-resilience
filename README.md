# Nepal import resilience

Live page: https://nepal-import-resilience-site.vercel.app

Nepal buys most of its goods from a few countries. This project looks at how dependent it is, and what could happen if
one of them stopped selling.

It uses 12 years of customs data, with MySQL, Python and a Streamlit dashboard.

## What came out

For the year 2082/83:

- India supplied 57.7% of imports and China 20.3%. In 2071/72 it was 64.6% and 12.6%.
- 560 of 1,156 product groups get at least 80% of their imports from one country.
- If India stopped for a year, the other current suppliers could cover about 7% of the loss, if they can sell 25% more.
  Even if they sold twice as much, it would be about 17%.
- 736 products had no other supplier country. The biggest are diesel, petrol and LPG.

The 2015 border disruption (2072/73) is a real example. Imports from India fell in 469 product groups, and increases from
other countries matched only 19% of that. Part of the fall was price: diesel dropped 40% in value but only 11% in quantity.

The project also tries to predict which imports will fall by 30% or more next year. This part is weak:

| Model | Precision | Recall | F1 | PR-AUC |
|---|---|---|---|---|
| Logistic regression | 0.278 | 0.366 | 0.316 | 0.285 |
| Gradient boosting | 0.164 | 0.793 | 0.271 | 0.264 |
| Guessing | | | | 0.089 |

It is better than guessing, but about 5 of every 6 gradient boosting alerts were wrong.

## Run it

1. Download `nepal_fts_records.csv.gz` from https://doi.org/10.17632/89cjvbr8hx.1 and put it in `data` (do not unzip it)
2. Start MySQL. If it has a password, copy `.env.example` to `.env` and add it
3. Run:

```
pip install -r requirements.txt
python run_all.py
python -m streamlit run app.py
```

The results are saved in `output`, so the dashboard opens without MySQL. To only see it, run the first and last command.

`python -m pytest` runs the tests.

The `site` folder has a web version of the results. `python make_site.py` updates its data.

## Things to keep in mind

- The 25% extra supply is an assumption, not data. It can be changed in `config/assumptions.json` or in the dashboard.
- The data is yearly, so it cannot show short delays or shortages.
- Values are in rupees and include inflation.
- Informal trade across the open border is not in customs data.
- 2075/76 has no country details, so only its total is used.
- Product codes changed over the years. The project uses the harmonized codes, but some falls may still come from this.
- The 2015 earthquake also affected 2072/73, so the disruption is not the only cause.

Data: Bishal Khatiwada, Harmonised Nepal Customs Trade Records, 2026 (CC BY 4.0), from Department of Customs reports.
