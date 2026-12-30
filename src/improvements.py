"""Part 6: suggestions, written only when the numbers support them.

Run:  python src/improvements.py
"""
import json

import pandas as pd

from db import ROOT
from disruption import load_assumptions

HIGH_SHARE = 80          # % from one country that we call high dependence


def suggest(dependence, names, products, history, spare):
    """Each suggestion has an action, the evidence and what to check first."""
    out = []
    total = dependence.imports_bn.sum()
    risky = dependence[dependence.top_share_pct >= HIGH_SHARE]
    if len(risky):
        top = "; ".join(f"{names.get(r.hs4, r.hs4)[:60]} ({r.hs4}, {r.top_share_pct:.0f}% from {r.top_supplier})"
                        for r in risky.head(5).itertuples())
        out.append({"action": "Give priority to the largest product groups that rely on one country",
                    "evidence": f"{len(risky)} of {len(dependence)} groups get {HIGH_SHARE}% or more from one country. "
                                f"They are {100 * risky.imports_bn.sum() / total:.1f}% of import value. Largest: {top}.",
                    "check_first": "Dependence may be sensible if that supplier is close and cheap. Compare the cost."})
    if products is not None and len(products):
        hit = products[products.lost > 0]
        no_help = hit[hit.n_other == 0]
        some = hit[(hit.n_other > 0) & (hit.uncovered > 0)]
        if len(some):
            big = some.groupby("chapter").uncovered.sum().nlargest(3)
            out.append({"action": "Agree backup contracts with countries that already supply the product",
                        "evidence": f"In '{products.scenario.iloc[0]}', {len(some)} products have another supplier but still "
                                    f"fall short. Largest gaps: " + ", ".join(f"{k} (Rs {v / 1e6:.1f} bn)" for k, v in big.items())
                                    + f". This assumes other countries can sell {spare:.0%} more.",
                        "check_first": "Ask importers whether those suppliers can really send more, and by which route."})
        if len(no_help):
            big = no_help.groupby("chapter").uncovered.sum().nlargest(3)
            out.append({"action": "Consider reserve stock, substitutes, or finding a second supplier",
                        "evidence": f"{len(no_help)} products had no other supplier country that year (Rs "
                                    f"{no_help.lost.sum() / 1e6:.1f} bn). Largest: "
                                    + ", ".join(f"{k} (Rs {v / 1e6:.1f} bn)" for k, v in big.items()) + ".",
                        "check_first": "Some goods, such as fresh food or electricity, cannot be stored."})
    if history:
        out.append({"action": "Use the 2072/73 experience to choose a realistic spare capacity",
                    "evidence": f"Imports from India fell in {history['groups_that_fell']} of {history['groups']} groups that year. "
                                f"Other countries' increases matched {history['replaced_pct']:.0f}% of the lost value.",
                    "check_first": "The 2015 earthquake, prices and demand also changed that year, so this is not proof of cause."})
    return out


if __name__ == "__main__":
    o = ROOT / "output"
    dep = pd.read_csv(o / "product_dependence.csv", dtype={"hs4": str})
    label = pd.read_csv(o / "group_names.csv", dtype=str).fillna("").set_index("hs4").largest_product.to_dict()
    prod = pd.read_csv(o / "scenario_products.csv", dtype={"hs8": str, "hs4": str, "hs2": str})
    first = prod[prod.scenario == prod.scenario.iloc[0]]
    items = suggest(dep, label, first,
                    json.loads((o / "history_check.json").read_text()), load_assumptions()["spare_capacity"])
    (o / "improvements.json").write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    for n, i in enumerate(items, 1):
        print(f"\n{n}. {i['action']}\n   Evidence: {i['evidence']}\n   Check first: {i['check_first']}")
