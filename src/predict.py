"""Part 3: predict which product groups will see imports fall sharply next year.

Target: import value falls by 30% or more from this year to the next.
Inputs: only what is known at the end of this year.

The split is by time: older years train the models, the second newest year picks
the model and threshold, and the newest year is used once for the final scores.
Product groups use 4-digit HS 2022 codes, because 8-digit codes change over time.

Run:  python src/predict.py
"""
import json

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score,
                             precision_recall_curve, precision_score, recall_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from db import ROOT, connect
from queries import group_names, import_lines

DROP = 0.30                # a fall of 30% or more counts as sharp
MIN_VALUE_000 = 10_000     # skip groups under 1 crore rupees: tiny ones jump around
NUMERIC = ["log_value", "growth", "biggest_fall_so_far", "hhi", "top_share",
           "india_share", "suppliers", "all_imports_growth"]
FEATURES = ["hs2", *NUMERIC]


def build_table(lines):
    """One row per product group and year t, with features from years <= t."""
    years = sorted(lines.fiscal_year.unique())
    value = (lines.pivot_table(index="hs4", columns="fiscal_year", values="value_000", aggfunc="sum")
             .reindex(columns=years).fillna(0.0))
    # 2075/76 has product totals but no country detail
    named = lines[lines.partner_code != "UNK"]
    by_country = named.groupby(["fiscal_year", "hs4", "partner_code"]).value_000.sum()
    share = by_country / by_country.groupby(level=[0, 1]).transform("sum")
    india = share[share.index.get_level_values(2) == "IND"].droplevel(2)
    grouped = share.groupby(level=[0, 1])
    supply = pd.DataFrame({"hhi": (share ** 2).groupby(level=[0, 1]).sum(),
                           "top_share": grouped.max(), "suppliers": grouped.size()})
    supply["india_share"] = india.reindex(supply.index).fillna(0.0)
    growth = np.log((value + 1).div((value + 1).shift(axis=1))).clip(-3, 3)
    total = value.sum()
    rows = []
    for i in range(1, len(years)):
        year = years[i]
        if year not in set(named.fiscal_year):
            continue                   # cannot describe its suppliers
        keep = value.index[value[year] >= MIN_VALUE_000]
        t = pd.DataFrame({"hs4": keep, "year": year, "hs2": keep.str[:2],
                          "value_000": value.loc[keep, year].to_numpy(),
                          "growth": growth.loc[keep, year].to_numpy(),
                          "biggest_fall_so_far": growth.loc[keep, years[1:i + 1]].min(axis=1).to_numpy()})
        t["log_value"] = np.log(t.value_000)
        t["all_imports_growth"] = np.log(total[year] / total[years[i - 1]])
        t = t.join(supply.loc[year], on="hs4")
        t["next_year"] = years[i + 1] if i + 1 < len(years) else None
        if i + 1 < len(years):
            t["next_value_000"] = value.loc[keep, years[i + 1]].to_numpy()
            t["sharp_fall"] = (t.next_value_000 <= (1 - DROP) * t.value_000).astype(int)
        rows.append(t)
    return pd.concat(rows, ignore_index=True)


def make_models():
    """'balanced' makes the rarer sharp falls count more in training."""
    def prepare():
        return ColumnTransformer([
            ("chapter", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["hs2"]),
            ("numbers", StandardScaler(), NUMERIC)])
    return {
        "Logistic regression": make_pipeline(prepare(), LogisticRegression(
            class_weight="balanced", C=0.3, max_iter=3000)),
        "Gradient boosting": make_pipeline(prepare(), HistGradientBoostingClassifier(
            class_weight="balanced", learning_rate=0.05, max_iter=150, max_leaf_nodes=15,
            min_samples_leaf=30, l2_regularization=1.0, random_state=42))}


def best_threshold(y, p):
    precision, recall, cut = precision_recall_curve(y, p)
    f1 = 2 * precision * recall / (precision + recall + 1e-12)
    return float(cut[f1[:-1].argmax()])


def train(table):
    known = table[table.sharp_fall.notna()].astype({"sharp_fall": int})
    targets = sorted(known.next_year.unique())
    if len(targets) < 4:
        raise ValueError("At least 6 years of data are needed.")
    test_year, check_year = targets[-1], targets[-2]
    old = known[known.next_year < check_year]
    check = known[known.next_year == check_year]
    test = known[known.next_year == test_year]
    result = {"train_target_years": [str(y) for y in targets[:-2]], "check_year": check_year,
              "test_year": test_year, "test_groups": len(test), "test_falls": int(test.sharp_fall.sum()),
              "pr_auc_of_guessing": float(test.sharp_fall.mean()),
              # simple rule: the groups that fell most this year fall again
              "pr_auc_of_simple_rule": float(average_precision_score(test.sharp_fall, -test.growth)),
              "models": {}}
    for name, model in make_models().items():
        model.fit(old[FEATURES], old.sharp_fall)
        p_check = model.predict_proba(check[FEATURES])[:, 1]
        cut = best_threshold(check.sharp_fall, p_check)
        both = pd.concat([old, check])
        p = make_models()[name].fit(both[FEATURES], both.sharp_fall).predict_proba(test[FEATURES])[:, 1]
        alert = p >= cut
        result["models"][name] = {
            "check_pr_auc": float(average_precision_score(check.sharp_fall, p_check)),
            "threshold": cut,
            "precision": float(precision_score(test.sharp_fall, alert, zero_division=0)),
            "recall": float(recall_score(test.sharp_fall, alert, zero_division=0)),
            "f1": float(f1_score(test.sharp_fall, alert, zero_division=0)),
            "pr_auc": float(average_precision_score(test.sharp_fall, p))}
    best = max(result["models"], key=lambda n: result["models"][n]["check_pr_auc"])
    result["best_model"] = best
    # Forecast for the year after the data ends, trained on every known year
    now = table[table.next_year.isna()].copy()
    now["risk_score"] = make_models()[best].fit(known[FEATURES], known.sharp_fall).predict_proba(now[FEATURES])[:, 1]
    return result, now.sort_values("risk_score", ascending=False)


if __name__ == "__main__":
    connection = connect()
    data = import_lines(connection)
    connection.close()
    metrics, forecast = train(build_table(data))
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    forecast = forecast.join(group_names(data).rename("largest_product"), on="hs4")
    forecast[["hs4", "largest_product", "value_000", "top_share", "india_share", "risk_score"]].to_csv(
        out / "forecast.csv", index=False)
    print(f"Test year {metrics['test_year']}: {metrics['test_falls']} of {metrics['test_groups']} groups fell sharply")
    print(pd.DataFrame(metrics["models"]).T[["precision", "recall", "f1", "pr_auc"]].astype(float).round(3))
    print(f"PR-AUC of guessing: {metrics['pr_auc_of_guessing']:.3f}   "
          f"of the simple rule: {metrics['pr_auc_of_simple_rule']:.3f}")
    print("Chosen on the check year:", metrics["best_model"])
