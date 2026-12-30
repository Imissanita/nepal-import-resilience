"""Part 1: check the customs file and load it into MySQL.

Run:  python src/load_data.py
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

from db import ROOT, connect

FILE_NAMES = ("nepal_fts_records.csv.gz", "nepal_fts_records.csv")
REQUIRED = ("fiscal_year", "flow", "level", "hs8", "value")
NOT_FLAGGED = {"", "0", "0.0", "false", "no", "none", "nan", "[]", "<na>"}


def find_file():
    for name in FILE_NAMES:
        if (ROOT / "data" / name).exists():
            return ROOT / "data" / name
    sys.exit("Put nepal_fts_records.csv.gz in the data folder first (see README).")


def match_columns(header, wanted):
    """Find the real header name for each column we need."""
    lower = {h.lower().strip(): h for h in header}
    found = {key: next((lower[n.lower()] for n in names if n.lower() in lower), None)
             for key, names in wanted.items() if key != "note"}
    missing = [k for k in REQUIRED if not found[k]]
    if not (found["partner_code"] or found["partner_name"]):
        missing.append("partner_code or partner_name")
    if missing:
        raise ValueError(f"Could not find: {missing}\nThe file has: {list(header)}\n"
                         "Add the right names in config/columns.json.")
    return {k: v for k, v in found.items() if v}


def tidy_year(text):
    """Turn 2071/72, 2071-72, 2071_72 or 2071/2072 into 2071/72."""
    m = re.search(r"(20\d\d)", str(text))
    if not m:
        raise ValueError(f"Cannot read fiscal year: {text!r}")
    start = int(m.group(1))
    return f"{start}/{(start + 1) % 100:02d}"


def clean(raw, wanted):
    """Return one tidy row per year, flow, product and country."""
    col = match_columns(raw.columns, wanted)
    # The file holds commodity rows AND commodity x partner rows. Each set adds
    # up to the full total, so keeping both would count everything twice.
    # Use country rows. Where a year has none, use its commodity rows instead,
    # so the year's total is right, and mark the country as unknown.
    is_partner = raw[col["level"]].astype(str).str.lower().str.contains("partner")
    if not is_partner.any():
        raise ValueError("No partner-level rows. Check the 'level' column.")
    key = raw[col["fiscal_year"]].astype(str) + "|" + raw[col["flow"]].astype(str)
    no_country = ~key.isin(set(key[is_partner]))
    raw = raw[is_partner | no_country]
    no_country = no_country.loc[raw.index]
    if "quantity" in col:              # rows with no value and no quantity hold nothing
        empty = raw[col["value"]].fillna("").eq("") & raw[col["quantity"]].fillna("").eq("")
        if empty.any():
            print(f"Left out {int(empty.sum())} row(s) with no value and no quantity")
        raw, no_country = raw[~empty], no_country[~empty]
    df = pd.DataFrame(index=raw.index)
    years = {y: tidy_year(y) for y in raw[col["fiscal_year"]].unique()}
    df["fiscal_year"] = raw[col["fiscal_year"]].map(years)
    df["flow"] = raw[col["flow"]].astype(str).str.lower().str[0].map(
        {"i": "import", "m": "import", "e": "export", "x": "export"})
    digits = raw[col["hs8"]].astype(str).str.replace(r"\.0$", "", regex=True).str.replace(r"\D", "", regex=True)
    df["hs8"] = digits.str.zfill(8)
    name = raw[col.get("partner_name", col.get("partner_code"))].astype(str).str.strip()
    df["partner_name"] = name
    if "partner_code" in col:
        code = raw[col["partner_code"]].astype("string").str.strip()
        df["partner_code"] = code.where(code.notna() & (code != ""), name).astype(str)
    else:
        df["partner_code"] = name.replace({"India": "IND", "China": "CHN"})
    df.loc[no_country, ["partner_code", "partner_name"]] = ["UNK", "Country not published"]
    if "hs6_2022" in col:
        new = raw[col["hs6_2022"]].fillna("").astype(str)
        df["hs4"] = new.where(new.str.fullmatch(r"\d{6}"), df["hs8"]).str[:4]
    else:
        df["hs4"] = df["hs8"].str[:4]
    df["quantity"] = pd.to_numeric(raw[col["quantity"]], errors="coerce") if "quantity" in col else float("nan")
    df["unit"] = raw[col["unit"]].fillna("").astype(str) if "unit" in col else ""
    df["description"] = (raw[col["description"]].fillna("").astype(str).str.strip().str[:500]
                         if "description" in col else df["hs8"])
    df["value_000"] = pd.to_numeric(raw[col["value"]], errors="coerce")
    flags = [c for c in raw.columns if re.match(r"(?i)^f[1-7](\b|_)|.*flag", c)]
    df["flagged"] = 0
    for c in flags:
        df["flagged"] |= (~raw[c].astype(str).str.strip().str.lower().isin(NOT_FLAGGED)).astype(int)

    problems = []
    if df["flow"].isna().any():
        problems.append("unknown flow names")
    if (digits.str.len() > 8).any() or not df["hs8"].str[:2].between("01", "99").all():
        problems.append("product codes that are not valid 8-digit codes")
    if df["value_000"].isna().any():
        problems.append(f"{int(df['value_000'].isna().sum())} values that are empty or not numbers")
    if (df["value_000"] < 0).any():
        problems.append("negative values")
    if problems:
        raise ValueError("Data problems: " + "; ".join(problems))
    return df


def insert(cur, table, df):
    marks = ", ".join(["%s"] * df.shape[1])
    sql = f"INSERT INTO {table} ({', '.join(df.columns)}) VALUES ({marks})"
    df = df.astype(object)
    rows = df.where(df.notna(), None).values.tolist()
    for i in range(0, len(rows), 10_000):
        cur.executemany(sql, rows[i:i + 10_000])


def load(df, conn):
    keys = ["fiscal_year", "flow", "hs8", "partner_code"]
    trade = df.groupby(keys, as_index=False).agg(
        hs4=("hs4", "first"), quantity=("quantity", "sum"), unit=("unit", "first"), units=("unit", "nunique"),
        value_000=("value_000", "sum"), flagged=("flagged", "max"))
    trade.insert(5, "hs2", trade["hs4"].str[:2])
    trade.loc[trade.pop("units") > 1, ["quantity", "unit"]] = None
    newest = df.sort_values("fiscal_year")
    products = newest.drop_duplicates("hs8", keep="last")[["hs8", "description"]].copy()
    partners = newest.drop_duplicates("partner_code", keep="last")[["partner_code", "partner_name"]]
    schema = re.sub(r"--.*", "", (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8"))
    with conn.cursor() as cur:
        for statement in filter(str.strip, schema.split(";")):
            cur.execute(statement)
        insert(cur, "partners", partners)
        insert(cur, "products", products)
        insert(cur, "trade", trade)
        conn.commit()
        cur.execute("SELECT COUNT(*), SUM(value_000) FROM trade")
        count, total = cur.fetchone()
    if count != len(trade) or abs(total - df["value_000"].sum()) > 1e-6 * max(total, 1):
        raise RuntimeError("MySQL totals do not match the file.")
    return count


if __name__ == "__main__":
    raw_data = pd.read_csv(find_file(), dtype=str, encoding="utf-8-sig", keep_default_na=False)
    wanted_cols = json.loads((ROOT / "config" / "columns.json").read_text(encoding="utf-8"))
    print("Columns used:", match_columns(raw_data.columns, wanted_cols))
    tidy = clean(raw_data, wanted_cols)
    connection = connect()
    n = load(tidy, connection)
    connection.close()
    print(f"Loaded {n:,} rows, {tidy.fiscal_year.min()} to {tidy.fiscal_year.max()}")
    imports = tidy[tidy.flow == "import"].groupby("fiscal_year").value_000.sum() / 1e6
    gaps = sorted(tidy[tidy.partner_code == "UNK"].fiscal_year.unique())
    if gaps:
        print("No country detail in the source for:", ", ".join(gaps))
    print("\nImports in billion rupees. Compare these with the official Department of Customs totals:")
    print(imports.round(2).to_string())
