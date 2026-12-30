"""Makes SIMULATED customs rows, only to test that the code runs.
Never report results from this file."""
import numpy as np
import pandas as pd


def simulate_records(groups=300, seed=0):
    g = np.random.default_rng(seed)
    codes = sorted({f"{g.integers(1, 98):02d}{g.integers(1, 30):02d}" for _ in range(groups)})
    partners = [("IND", "India"), ("CHN", "China"), ("ARE", "United Arab Emirates"), ("IDN", "Indonesia"), ("USA", "United States")]
    rows = []
    for flow, scale in (("import", 1.0), ("export", 0.08)):
        for hs4 in codes:
            for tail in ("1000", "9000")[:g.integers(1, 3)]:
                size, shaky = np.exp(g.normal(11, 1.5)) * scale, g.random() < .3
                share = g.dirichlet([3, 1, .3, .3, .3])
                used = g.random(5) < [.97, .7, .3, .3, .3]
                for y in range(2071, 2083):
                    size *= np.exp(g.normal(.08, .7 if shaky else .15))
                    for (code, name), s, u in zip(partners, share, used):
                        if u:
                            v = round(size * s * (.6 if code == "IND" and y == 2072 else 1), 3)
                            rows.append((f"{y}/{(y + 1) % 100}", flow, "commodity_partner", hs4 + tail, f"Product {hs4}{tail}", code, name, v, 0))
    df = pd.DataFrame(rows, columns=["fiscal_year", "flow", "level", "hs8", "description", "partner_iso3", "partner_name", "value_npr_000", "F1"])
    total = df.groupby(["fiscal_year", "flow", "hs8", "description"], as_index=False).value_npr_000.sum().assign(level="commodity", F1=0)
    return pd.concat([df, total], ignore_index=True)[df.columns]
