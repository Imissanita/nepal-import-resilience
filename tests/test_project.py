"""Tests use small made-up examples with answers worked out by hand, and
simulated data. They are NOT results."""
import json
import sys
from pathlib import Path

import pandas as pd
import pymysql
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from db import connect
from disruption import simulate, summary, what_happened
from improvements import suggest
from load_data import clean, load, match_columns, tidy_year
from predict import FEATURES, build_table, train
from queries import import_lines, run_all
from simulated_data import simulate_records

WANTED = json.loads((ROOT / "config" / "columns.json").read_text())
#        year       flow     level        code       name    country value flag
SMALL = [("2081/82", "import", "partner", "27101900", "Diesel", "IND", 80, ""),
         ("2081/82", "import", "partner", "27101900", "Diesel", "ARE", 20, ""),
         ("2081/82", "import", "commodity", "27101900", "Diesel", None, 100, ""),
         ("2082/83", "import", "partner", "27101900", "Diesel", "IND", 60, ""),
         ("2082/83", "import", "partner", "27101900", "Diesel", "ARE", 40, "F1"),
         ("2082/83", "import", "partner", "1012100", "Horses", "IND", 100, ""),
         ("2082/83", "export", "partner", "09024000", "Tea", "IND", 50, "")]
COLS = ["fiscal_year", "flow", "level", "hs8", "description", "partner", "value_npr_000", "flags"]


def small():
    return pd.DataFrame(SMALL, columns=COLS).assign(partner_iso3=lambda d: d.partner)


@pytest.fixture
def conn():
    try:
        c = connect("nepal_trade_test")
    except pymysql.err.OperationalError as error:
        pytest.skip(f"MySQL is not available: {error}")
    yield c
    with c.cursor() as cur:
        cur.execute("DROP DATABASE nepal_trade_test")
    c.close()


@pytest.fixture(scope="module")
def big():
    df = clean(simulate_records(), WANTED)
    return df[df.flow == "import"].assign(hs2=lambda d: d.hs8.str[:2])


def test_year_formats():
    assert {tidy_year(y) for y in ("2071/72", "2071-72", "2071_72", "2071/2072", "FY 2071/72")} == {"2071/72"}
    assert tidy_year("2099/00") == "2099/00"


def test_missing_column_gives_a_clear_message():
    with pytest.raises(ValueError, match="Could not find.*value"):
        match_columns(["fiscal_year", "flow", "level", "hs8", "partner"], WANTED)


def test_cleaning():
    df = clean(small(), WANTED)
    assert df.value_000.sum() == 350                 # commodity row is not counted twice
    assert "01012100" in set(df.hs8)                 # lost zero is put back
    assert df.flagged.sum() == 1


@pytest.mark.parametrize("change,message", [
    (("value_npr_000", "abc"), "not numbers"), (("value_npr_000", -5), "negative"),
    (("flow", "transit"), "unknown flow"), (("hs8", "123456789"), "8-digit")])
def test_bad_rows_are_refused(change, message):
    raw = small().astype(object)
    raw.loc[0, change[0]] = change[1]
    with pytest.raises(ValueError, match=message):
        clean(raw, WANTED)


def test_year_without_countries_keeps_its_total():
    raw = small()
    raw = raw[~((raw.fiscal_year == "2081/82") & (raw.level == "partner"))]
    df = clean(raw, WANTED)
    old = df[df.fiscal_year == "2081/82"]
    assert old.partner_code.tolist() == ["UNK"] and old.value_000.sum() == 100


def test_new_product_codes_are_used():
    raw = small().assign(hs6_2022="852900")
    assert set(clean(raw, WANTED).hs4) == {"8529"}
    assert set(clean(raw.assign(hs6_2022=""), WANTED).hs4) == {"2710", "0101", "0902"}


def test_sql_matches_hand_calculation(conn):
    df = clean(small(), WANTED)
    assert load(df, conn) == 6
    assert load(df, conn) == 6                       # loading twice is safe
    r = run_all(conn)
    share = r["supplier_share_by_year"].set_index(["fiscal_year", "partner_code"]).share_pct
    assert share["2081/82", "IND"] == 80 and share["2082/83", "IND"] == 80     # 160 of 200
    diesel = r["product_dependence"].set_index("hs4").loc["2710"]
    assert (diesel.supplier_countries, diesel.top_supplier, diesel.top_share_pct) == (2, "IND", 60)
    assert diesel.hhi == pytest.approx(.52)          # 0.6^2 + 0.4^2
    assert r["quality_flags"].set_index("fiscal_year").flagged_value_pct["2082/83"] == 20
    assert import_lines(conn).value_000.sum() == 300


def latest():
    rows = [("A", "IND", 100.), ("A", "CHN", 200.), ("B", "IND", 50.), ("C", "CHN", 40.)]
    return pd.DataFrame(rows, columns=["hs8", "partner_code", "value_000"]).assign(
        hs4="x", hs2="x", chapter="x", description="x")


def test_disruption_by_hand():
    t = simulate(latest(), "IND", 1, 0, .25).set_index("hs8")
    assert t.covered.to_dict() == {"A": 50, "B": 0, "C": 0}      # 25% of China's 200
    s = summary(t)
    assert s["lost_bn"] * 1e6 == pytest.approx(150)
    assert s["covered_pct_of_lost"] == pytest.approx(100 / 3)
    assert s["products_with_no_other_supplier"] == 1             # product B
    t = simulate(latest(), "IND", 1, .5, .25).set_index("hs8")   # half of China is stuck
    assert t.lost["A"] == 200 and t.covered["A"] == 25


def test_unnamed_countries_cannot_help():
    t = simulate(latest().replace({"partner_code": {"CHN": "XNS"}}), "IND", 1, 0, .25)
    assert t.covered.sum() == 0 and summary(t)["products_with_no_other_supplier"] == 2


def test_disruption_limits():
    assert simulate(latest(), "IND", 1, 0, 100).covered.sum() == 100    # never more than lost
    with pytest.raises(ValueError):
        simulate(latest(), "IND", 1.5, 0, .2)
    with pytest.raises(ValueError):
        simulate(latest(), "XXX", 1, 0, .2)


def test_history_by_hand():
    rows = [("2071/72", "a", "IND", 100.), ("2072/73", "a", "IND", 60.), ("2071/72", "a", "CHN", 10.),
            ("2072/73", "a", "CHN", 20.), ("2071/72", "b", "IND", 10.), ("2072/73", "b", "IND", 15.)]
    h = what_happened(pd.DataFrame(rows, columns=["fiscal_year", "hs4", "partner_code", "value_000"]))
    assert h["groups_that_fell"] == 1 and h["replaced_pct"] == pytest.approx(25)     # 10 of 40


def test_features_do_not_see_the_future(big):
    """Changing the last year must not change any earlier feature."""
    before = build_table(big)
    changed = big.copy()
    changed.loc[changed.fiscal_year == "2082/83", "value_000"] *= 7
    after = build_table(changed)
    old = before.year < "2082/83"
    pd.testing.assert_frame_equal(before.loc[old, FEATURES], after.loc[after.year < "2082/83", FEATURES])


def test_year_without_countries_is_not_a_starting_year(big):
    gap = big.assign(partner_code=big.partner_code.where(big.fiscal_year != "2075/76", "UNK"))
    table = build_table(gap)
    assert "2075/76" not in set(table.year) and "2075/76" in set(table.next_year)
    assert table[FEATURES].notna().all().all()


def test_training_uses_time_order(big):
    metrics, forecast = train(build_table(big))
    assert max(metrics["train_target_years"]) < metrics["check_year"] < metrics["test_year"] == "2082/83"
    assert all(0 <= m["pr_auc"] <= 1 for m in metrics["models"].values())
    assert set(forecast.year) == {"2082/83"}


def test_suggestions_need_evidence():
    safe = pd.DataFrame({"hs4": ["1"], "imports_bn": [1.], "top_share_pct": [40.], "top_supplier": ["IND"]})
    assert suggest(safe, {}, None, None, .25) == []
    assert len(suggest(safe.assign(top_share_pct=95.), {}, None, None, .25)) == 1
