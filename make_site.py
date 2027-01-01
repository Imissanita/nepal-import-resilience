"""Makes site/data.js from the files in output/.  Run:  python make_site.py"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
NOT_COUNTRIES = ["XNS", "XMC", "XOC", "EUN"]

latest = pd.read_csv(OUT / "latest_imports.csv", dtype={"hs8": str, "hs4": str, "hs2": str})
size = latest.groupby(["partner_code", "partner_name"]).value_000.sum().sort_values(ascending=False).reset_index()
size = size.drop_duplicates("partner_code")
code = {c: i for i, c in enumerate(size.partner_code)}
chapters = sorted(latest.chapter.unique())
# product: [code, description, chapter number, [country number, value, country number, value, ...]]
products = [[hs8, g.description.iloc[0], chapters.index(g.chapter.iloc[0]),
             [x for c, v in zip(g.partner_code, g.value_000) for x in (code[c], round(v) if v >= 100 else round(v, 3))]]
            for hs8, g in latest.groupby("hs8")]
share = pd.read_csv(OUT / "supplier_share_by_year.csv")
years = pd.read_csv(OUT / "yearly_totals.csv")
dep = pd.read_csv(OUT / "product_dependence.csv")
data = {
    "year": str(latest.fiscal_year.iloc[0]),
    "countries": [[c, n, int(c not in NOT_COUNTRIES)] for c, n in zip(size.partner_code, size.partner_name)],
    "chapters": chapters, "products": products,
    "years": years.fiscal_year.tolist(),
    "share": {c: share[share.partner_code == c].set_index("fiscal_year").share_pct.reindex(years.fiscal_year)
              .astype(object).where(lambda s: s.notna(), None).tolist() for c in ("IND", "CHN")},
    "groups": len(dep), "one_country_groups": int((dep.top_share_pct >= 80).sum()),
    "history": json.loads((OUT / "history_check.json").read_text()),
    "fuel": pd.read_csv(OUT / "shock_fuel.csv").to_dict("records"),
    "metrics": json.loads((OUT / "metrics.json").read_text())}
(ROOT / "site" / "data.js").write_text("const DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                       encoding="utf-8")
