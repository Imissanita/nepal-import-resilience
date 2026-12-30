"""Dashboard.  Run:  python -m streamlit run app.py"""
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from disruption import load_assumptions, simulate, summary  # noqa: E402

OUT = ROOT / "output"
BLUE, ORANGE, GREY = "#2a6fbb", "#d9822b", "#9aa5b1"
CODES = {"hs8": str, "hs4": str, "hs2": str}
st.set_page_config(page_title="Nepal import resilience", layout="wide")
st.title("Nepal import supply chain resilience")
st.caption("Data: Harmonised Nepal Customs Trade Records (Khatiwada, 2026), from Department of Customs reports. "
           "Yearly values in Nepali rupees, not adjusted for inflation.")
if not (OUT / "improvements.json").exists():
    st.warning("No results yet. Run `python run_all.py` first, then refresh this page.")
    st.stop()


def read(name):
    return pd.read_csv(OUT / f"{name}.csv", dtype=CODES)


def show(fig, height=380):
    fig.update_layout(height=height, margin=dict(l=0, r=10, t=10, b=0), legend_title_text="",
                      legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig)


names = read("group_names").fillna("").set_index("hs4").largest_product
tabs = st.tabs(["Overview", "Dependence", "Disruption", "Prediction", "Improvements"])

with tabs[0]:
    totals, share = read("yearly_totals"), read("supplier_share_by_year")
    last = totals.iloc[-1]
    india = share[(share.fiscal_year == last.fiscal_year) & (share.partner_code == "IND")].share_pct.sum()
    a, b, c = st.columns(3)
    a.metric(f"Imports, {last.fiscal_year}", f"Rs {last.imports_bn:,.0f} bn")
    b.metric(f"Exports, {last.fiscal_year}", f"Rs {last.exports_bn:,.0f} bn")
    c.metric("Imports from India", f"{india:.1f}%")
    st.subheader("Imports and exports by year")
    show(px.line(totals.rename(columns={"imports_bn": "Imports", "exports_bn": "Exports"}), x="fiscal_year",
                 y=["Imports", "Exports"], markers=True, color_discrete_sequence=[BLUE, ORANGE],
                 labels={"value": "Rs billion", "fiscal_year": "Fiscal year (BS)"}).update_yaxes(rangemode="tozero"))
    st.subheader("Share of imports from the five largest suppliers")
    top5 = share[share.fiscal_year == last.fiscal_year].nlargest(5, "imports_bn").partner_code
    show(px.line(share[share.partner_code.isin(top5)], x="fiscal_year", y="share_pct", color="partner_name", markers=True,
                 category_orders={"fiscal_year": list(totals.fiscal_year)},
                 labels={"share_pct": "Share of imports (%)", "fiscal_year": "Fiscal year (BS)"})
         .update_yaxes(rangemode="tozero"))

with tabs[1]:
    chapters = read("chapters_latest").head(15)
    st.subheader("Largest import categories and India's share")
    show(px.bar(chapters.iloc[::-1], x="imports_bn", y="chapter", color="india_share_pct", orientation="h",
                color_continuous_scale="Blues", range_color=(0, 100),
                labels={"imports_bn": "Rs billion", "chapter": "", "india_share_pct": "India share (%)"}), 480)
    st.subheader("Product groups that rely on one country")
    dep = read("product_dependence")
    limit = st.slider("Show groups where one country supplies at least (%)", 50, 100, 80, 5)
    view = dep[dep.top_share_pct >= limit].copy()
    view.insert(1, "largest product in group", view.hs4.map(names))
    st.write(f"{len(view)} of {len(dep)} groups, worth {100 * view.imports_bn.sum() / dep.imports_bn.sum():.1f}% of imports.")
    st.dataframe(view, hide_index=True)
    st.caption("HHI runs from near 0 (many suppliers) to 1 (one supplier). Codes are 4-digit HS groups.")

with tabs[2]:
    assumptions, latest = load_assumptions(), read("latest_imports")
    st.info("The settings below are ASSUMPTIONS, not customs data.")
    order = latest.groupby(["partner_code", "partner_name"]).value_000.sum().nlargest(30).reset_index()
    label = dict(zip(order.partner_code, order.partner_name))
    x, y = st.columns(2)
    country = x.selectbox("Country that is disrupted", list(label), format_func=label.get)
    blocked = y.slider("Share of its supply that stops", 0, 100, 100, 5, format="%d%%") / 100
    transit = x.slider("Share of goods from other countries that also gets stuck", 0, 100, 0, 5, format="%d%%",
                       help="Use this for an India border closure, because many goods from other countries arrive through India.") / 100
    spare = y.slider("How much more can other suppliers sell?", 0, 200, int(assumptions["spare_capacity"] * 100), 5,
                     format="%d%%") / 100
    result = simulate(latest, country, blocked, transit, spare)
    s = summary(result)
    m = st.columns(4)
    m[0].metric("Imports lost", f"{s['lost_pct_of_imports']:.1f}%", help=f"Rs {s['lost_bn']:.1f} bn for a full year")
    m[1].metric("Covered by others", f"{s['covered_pct_of_lost']:.1f}% of loss")
    m[2].metric("Still missing", f"Rs {s['uncovered_bn']:,.1f} bn")
    m[3].metric("Products with no other supplier", f"{s['products_with_no_other_supplier']:,}")
    chart = result.groupby("chapter", as_index=False)[["covered", "uncovered"]].sum().nlargest(12, "uncovered").iloc[::-1]
    chart[["covered", "uncovered"]] /= 1e6
    show(px.bar(chart.rename(columns={"covered": "Covered by others", "uncovered": "Still missing"}), y="chapter",
                x=["Covered by others", "Still missing"], orientation="h", color_discrete_sequence=[GREY, ORANGE],
                labels={"value": "Rs billion in a full year", "chapter": ""}), 440)
    st.subheader("Products with the largest gaps")
    gaps = result.nlargest(25, "uncovered")[["hs8", "description", "lost", "covered", "uncovered", "n_other"]].copy()
    gaps[["lost", "covered", "uncovered"]] = (gaps[["lost", "covered", "uncovered"]] / 1e6).round(2)
    st.dataframe(gaps.rename(columns={"lost": "lost (Rs bn)", "covered": "covered (Rs bn)",
                                      "uncovered": "missing (Rs bn)", "n_other": "other supplier countries"}), hide_index=True)
    history = json.loads((OUT / "history_check.json").read_text())
    if history:
        st.subheader("Reality check: the 2072/73 disruption")
        st.write(f"Imports from India fell in {history['groups_that_fell']:,} of {history['groups']:,} product groups, by "
                 f"Rs {history['fall_bn']:.1f} bn in total. Increases from other countries matched "
                 f"**{history['replaced_pct']:.0f}%** of that.")
        st.caption("Other things changed that year too, including the 2015 earthquake, so this shows what happened, not why.")
        st.write("**Main fuels from India.** Values fell more than quantities, which means prices fell too:")
        fuel = read("shock_fuel")
        st.dataframe(fuel, hide_index=True)

with tabs[3]:
    metrics = json.loads((OUT / "metrics.json").read_text())
    st.write(f"Question: which product groups will fall by 30% or more next year? In the test year "
             f"({metrics['test_year']}), {metrics['test_falls']} of {metrics['test_groups']} groups did.")
    scores = pd.DataFrame(metrics["models"]).T[["precision", "recall", "f1", "pr_auc"]].astype(float)
    scores.columns = ["Precision", "Recall", "F1", "PR-AUC"]
    st.dataframe(scores.style.format("{:.3f}"))
    chosen = scores.loc[metrics["best_model"], "PR-AUC"]
    baseline = max(metrics["pr_auc_of_guessing"], metrics["pr_auc_of_simple_rule"])
    st.write(f"PR-AUC to beat: {metrics['pr_auc_of_guessing']:.3f} for guessing and "
             f"{metrics['pr_auc_of_simple_rule']:.3f} for the simple rule 'what fell this year falls again'.")
    if chosen <= baseline * 1.1:
        st.warning("The chosen model is not clearly better than these baselines, so do not rely on the forecast.")
    st.subheader("Highest scores for the year after the data ends")
    forecast = read("forecast").head(25)
    forecast["value_000"] = (forecast.value_000 / 1e6).round(2)
    st.dataframe(forecast.rename(columns={"value_000": "imports (Rs bn)"}).round(3), hide_index=True)
    st.caption("risk_score ranks the groups. It is not a true probability, because training gives rare falls extra weight.")

with tabs[4]:
    for n, item in enumerate(json.loads((OUT / "improvements.json").read_text(encoding="utf-8")), 1):
        st.subheader(f"{n}. {item['action']}")
        st.write(item["evidence"].replace("$", r"\$"))
        st.caption(f"Check first: {item['check_first']}")
