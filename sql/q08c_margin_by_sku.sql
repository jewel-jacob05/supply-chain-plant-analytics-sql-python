-- Q8c. Gross margin per case by SKU (price minus COGS), to see which products carry the plant.
WITH base AS (
    SELECT p.sku_id, p.cases_good,
           p.cases_produced * k.materials_cost_per_case * mi.materials_price_index AS materials_cost,
           p.scheduled_min / 60.0 * pl.conversion_cost_per_sched_hr                AS conversion_cost
    FROM production_log p
    JOIN lines l ON l.line_id = p.line_id
    JOIN plants pl ON pl.plant = l.plant
    JOIN skus k ON k.sku_id = p.sku_id
    JOIN materials_price_index mi ON mi.month = substr(p.date, 1, 7)
)
SELECT k.sku_id, k.sku_name, k.price_per_case,
       ROUND((SUM(materials_cost) + SUM(conversion_cost)) / SUM(cases_good), 2)               AS cogs_per_case,
       ROUND(k.price_per_case - (SUM(materials_cost) + SUM(conversion_cost)) / SUM(cases_good), 2) AS margin_per_case,
       ROUND(100.0 * (k.price_per_case - (SUM(materials_cost) + SUM(conversion_cost)) / SUM(cases_good))
             / k.price_per_case, 1)                                                          AS margin_pct
FROM base b JOIN skus k ON k.sku_id = b.sku_id
GROUP BY k.sku_id
ORDER BY margin_pct DESC;
