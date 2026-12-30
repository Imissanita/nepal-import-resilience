-- Each block starts with "-- name:". Values are in thousand rupees, so
-- dividing by 1e6 gives billion rupees. HHI is the sum of squared supplier
-- shares: 1 means one supplier, near 0 means many small suppliers.

-- name: yearly_totals
-- Imports, exports and the gap between them, for each year.
SELECT fiscal_year,
       ROUND(SUM(CASE WHEN flow = 'import' THEN value_000 ELSE 0 END) / 1e6, 2) AS imports_bn,
       ROUND(SUM(CASE WHEN flow = 'export' THEN value_000 ELSE 0 END) / 1e6, 2) AS exports_bn
FROM trade
GROUP BY fiscal_year
ORDER BY fiscal_year;

-- name: supplier_share_by_year
-- How dependent is Nepal on each country over time?
-- 2075/76 is left out, because the source has no country detail for it.
SELECT t.fiscal_year, t.partner_code, p.partner_name,
       ROUND(SUM(t.value_000) / 1e6, 2)               AS imports_bn,
       ROUND(100 * SUM(t.value_000) / MAX(y.total), 3) AS share_pct
FROM trade t
JOIN partners p ON p.partner_code = t.partner_code
JOIN (SELECT fiscal_year, SUM(value_000) AS total
      FROM trade WHERE flow = 'import' GROUP BY fiscal_year) y
  ON y.fiscal_year = t.fiscal_year
WHERE t.flow = 'import' AND t.partner_code <> 'UNK'
GROUP BY t.fiscal_year, t.partner_code, p.partner_name
ORDER BY t.fiscal_year, imports_bn DESC;

-- name: chapters_latest
-- What does Nepal import most, and how much of it comes from India?
SELECT c.hs2, c.name AS chapter,
       ROUND(SUM(t.value_000) / 1e6, 2) AS imports_bn,
       ROUND(100 * SUM(CASE WHEN t.partner_code = 'IND' THEN t.value_000 ELSE 0 END)
             / SUM(t.value_000), 1)     AS india_share_pct
FROM trade t
JOIN chapters c ON c.hs2 = t.hs2
WHERE t.flow = 'import'
  AND t.fiscal_year = (SELECT MAX(fiscal_year) FROM trade WHERE flow = 'import')
GROUP BY c.hs2, c.name
HAVING SUM(t.value_000) > 0
ORDER BY imports_bn DESC;

-- name: product_dependence
-- For each 4-digit product group in the latest year: how many countries
-- supply it, how big is the largest supplier, and what is the HHI?
-- Codes such as XNS (not specified) stay in the total but are not countries.
WITH by_country AS (
    SELECT t.hs4, t.partner_code, SUM(t.value_000) AS value_000
    FROM trade t
    WHERE t.flow = 'import'
      AND t.fiscal_year = (SELECT MAX(fiscal_year) FROM trade WHERE flow = 'import')
    GROUP BY t.hs4, t.partner_code
    HAVING SUM(t.value_000) > 0
), ranked AS (
    SELECT hs4, partner_code, value_000,
           SUM(value_000) OVER (PARTITION BY hs4) AS total,
           ROW_NUMBER() OVER (PARTITION BY hs4 ORDER BY
               CASE WHEN partner_code IN ('XNS', 'XMC', 'XOC', 'EUN') THEN 1 ELSE 0 END,
               value_000 DESC, partner_code) AS place
    FROM by_country
)
SELECT hs4,
       ROUND(MAX(total) / 1e6, 3)                                    AS imports_bn,
       SUM(CASE WHEN partner_code IN ('XNS', 'XMC', 'XOC', 'EUN') THEN 0 ELSE 1 END) AS supplier_countries,
       MAX(CASE WHEN place = 1 THEN partner_code END)                AS top_supplier,
       ROUND(100 * MAX(CASE WHEN place = 1 THEN value_000 / total END), 1) AS top_share_pct,
       ROUND(SUM(POWER(value_000 / total, 2)), 3)                    AS hhi
FROM ranked
GROUP BY hs4
ORDER BY imports_bn DESC;

-- name: shock_fuel
-- Fuel from India before and during the 2015 border disruption. Quantity
-- matters here, because world oil prices also fell in that period.
SELECT t.hs8, pr.description, t.unit,
       ROUND(SUM(CASE WHEN t.fiscal_year = '2071/72' THEN t.quantity END)) AS quantity_2071_72,
       ROUND(SUM(CASE WHEN t.fiscal_year = '2072/73' THEN t.quantity END)) AS quantity_2072_73,
       ROUND(100 * (SUM(CASE WHEN t.fiscal_year = '2072/73' THEN t.quantity END)
             / SUM(CASE WHEN t.fiscal_year = '2071/72' THEN t.quantity END) - 1), 1) AS quantity_change_pct,
       ROUND(100 * (SUM(CASE WHEN t.fiscal_year = '2072/73' THEN t.value_000 END)
             / SUM(CASE WHEN t.fiscal_year = '2071/72' THEN t.value_000 END) - 1), 1) AS value_change_pct
FROM trade t
JOIN products pr ON pr.hs8 = t.hs8
WHERE t.flow = 'import' AND t.partner_code = 'IND' AND t.hs4 IN ('2710', '2711')
  AND t.fiscal_year IN ('2071/72', '2072/73')
GROUP BY t.hs8, pr.description, t.unit
HAVING SUM(t.value_000) > 1000000 AND COUNT(DISTINCT t.fiscal_year) = 2
ORDER BY SUM(t.value_000) DESC;

-- name: quality_flags
-- How much of the import value does the source mark as suspect?
SELECT fiscal_year,
       SUM(flagged)                                                    AS flagged_rows,
       ROUND(100 * SUM(flagged * value_000) / NULLIF(SUM(value_000), 0), 2) AS flagged_value_pct
FROM trade
WHERE flow = 'import'
GROUP BY fiscal_year
ORDER BY fiscal_year;
