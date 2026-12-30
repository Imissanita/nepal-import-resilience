"""Part 2: run the SQL and save each result in output/.

Run:  python src/queries.py
"""
import re

import pandas as pd

from db import ROOT, connect


# Partner codes in the source that do not name a real country:
# not specified, many countries, other countries, European Union, not published
NON_SPECIFIC = ("XNS", "XMC", "XOC", "EUN", "UNK")


def query(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        df = pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
    for c in df.columns:            # MySQL decimals -> normal numbers
        if c not in ("hs2", "hs4", "hs8") and df[c].dtype == object:
            try:
                df[c] = pd.to_numeric(df[c])
            except (ValueError, TypeError):
                pass
    return df


def run_all(conn):
    text = (ROOT / "sql" / "02_analysis.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {name: query(conn, sql.strip().rstrip(";")) for name, sql in zip(parts[1::2], parts[2::2])}


def import_lines(conn):
    """Every import row, with its product group and names."""
    return query(conn, """
        SELECT t.fiscal_year, t.hs8, t.hs4, t.hs2, c.name AS chapter, pr.description,
               t.partner_code, p.partner_name, t.value_000
        FROM trade t
        JOIN products pr ON pr.hs8 = t.hs8
        JOIN chapters c ON c.hs2 = t.hs2
        JOIN partners p ON p.partner_code = t.partner_code
        WHERE t.flow = 'import' AND t.value_000 > 0""")


def group_names(lines):
    """Name each 4-digit group after its largest product in the newest year."""
    size = (lines.groupby(["hs4", "fiscal_year", "description"], as_index=False).value_000.sum()
            .sort_values(["fiscal_year", "value_000"]))
    return size.drop_duplicates("hs4", keep="last").set_index("hs4").description


if __name__ == "__main__":
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    connection = connect()
    for name, table in run_all(connection).items():
        table.to_csv(out / f"{name}.csv", index=False)
        print(f"\n=== {name} ({len(table)} rows) ===\n{table.head(12).to_string(index=False)}")
    lines = import_lines(connection)
    connection.close()
    lines[lines.fiscal_year == lines.fiscal_year.max()].to_csv(out / "latest_imports.csv", index=False)
    group_names(lines).rename("largest_product").to_csv(out / "group_names.csv")
