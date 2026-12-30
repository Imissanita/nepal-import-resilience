"""Parts 4 and 5: what happens if a supplier country stops?

For every 8-digit product in the latest year:
  lost      = blocked share x value from the country
              + transit_blocked share x value from all other countries
  available = value from other countries that still arrives
  covered   = the smaller of  lost  and  spare_capacity x available

So only countries that ALREADY sell that product to Nepal can help. Records
with no named country (such as 'Not specified') cannot help either.
Run:  python src/disruption.py
"""
import json

import numpy as np
import pandas as pd

from db import ROOT, connect
from queries import NON_SPECIFIC, import_lines

SHOCK = ("2071/72", "2072/73")     # the 2015 border disruption fell in 2072/73


def load_assumptions():
    return json.loads((ROOT / "config" / "assumptions.json").read_text(encoding="utf-8"))


def simulate(latest, country, blocked, transit_blocked, spare):
    """Return one row per product with lost, covered and uncovered value."""
    for name, v in (("blocked", blocked), ("transit_blocked", transit_blocked)):
        if not 0 <= v <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
    if spare < 0:
        raise ValueError("spare must be 0 or more")
    is_target = latest.partner_code == country
    named = ~is_target & ~latest.partner_code.isin(NON_SPECIFIC)
    if not is_target.any():
        raise ValueError(f"{country} is not a supplier in this year")
    d = latest.assign(target=latest.value_000.where(is_target, 0.0),
                      other=latest.value_000.where(~is_target, 0.0),
                      helpers=latest.value_000.where(named, 0.0), n_other=named.astype(int))
    t = d.groupby(["hs8", "hs4", "hs2", "chapter", "description"], as_index=False)[
        ["value_000", "target", "other", "helpers", "n_other"]].sum()
    t["lost"] = blocked * t.target + transit_blocked * t.other
    t["covered"] = np.minimum(t.lost, spare * (1 - transit_blocked) * t.helpers)
    t["uncovered"] = t.lost - t.covered
    return t


def summary(t):
    total, lost = t.value_000.sum(), t.lost.sum()
    hit = t[t.lost > 0]
    alone = hit[hit.n_other == 0]
    return {"lost_bn": lost / 1e6, "lost_pct_of_imports": 100 * lost / total,
            "covered_pct_of_lost": 100 * t.covered.sum() / lost if lost else 0.0,
            "uncovered_bn": t.uncovered.sum() / 1e6, "products_hit": len(hit),
            "products_with_no_other_supplier": len(alone),
            "typical_other_suppliers": float(hit.n_other.median()) if len(hit) else 0.0}


def what_happened(lines, country="IND", years=SHOCK):
    """A reality check: when imports from the country fell in 2072/73, did
    other countries sell more of the same product group?"""
    before, after = years
    if not {before, after} <= set(lines.fiscal_year):
        return None
    known = lines[~lines.partner_code.isin(NON_SPECIFIC)]
    d = known[known.fiscal_year.isin(years)].assign(side=lambda x: np.where(x.partner_code == country, "c", "o"))
    p = d.pivot_table(index="hs4", columns=["side", "fiscal_year"], values="value_000", aggfunc="sum", fill_value=0.0)
    p = p.reindex(columns=pd.MultiIndex.from_product([["c", "o"], years]), fill_value=0.0)
    fall = p["c", before] - p["c", after]
    fell = p[fall > 0]
    fall = fall[fall > 0]
    if fall.empty:
        return None
    others_before = fell["o", before].sum()
    rise = (fell["o", after] - fell["o", before]).clip(lower=0)
    replaced = np.minimum(rise, fall).sum()
    return {"groups_that_fell": int(len(fall)), "groups": int(len(p)), "fall_bn": float(fall.sum() / 1e6),
            "replaced_pct": float(100 * replaced / fall.sum()),
            "others_growth_pct": float(100 * (fell["o", after].sum() / others_before - 1)) if others_before else None}


if __name__ == "__main__":
    connection = connect()
    data = import_lines(connection)
    connection.close()
    a, out = load_assumptions(), ROOT / "output"
    out.mkdir(exist_ok=True)
    newest = data[data.fiscal_year == data.fiscal_year.max()]
    rows, details = [], []
    for s in a["scenarios"]:
        for spare in sorted({0.10, a["spare_capacity"], 0.50, 1.00}):
            try:
                result = simulate(newest, s["country"], s["blocked"], s["transit_blocked"], spare)
            except ValueError as error:
                print("Skipped:", s["name"], "-", error)
                break
            rows.append({"scenario": s["name"], "spare_capacity": spare, **summary(result)})
            if spare == a["spare_capacity"]:
                details.append(result.assign(scenario=s["name"]))
    pd.DataFrame(rows).to_csv(out / "scenarios.csv", index=False)
    pd.concat(details).to_csv(out / "scenario_products.csv", index=False)
    history = what_happened(data)
    (out / "history_check.json").write_text(json.dumps(history, indent=2))
    print("Uses the ASSUMPTIONS in config/assumptions.json\n")
    print(pd.DataFrame(rows).round({"lost_bn": 1, "lost_pct_of_imports": 1, "covered_pct_of_lost": 1, "uncovered_bn": 1}).to_string(index=False))
    print("\nWhat happened in 2072/73 (India):", history)
