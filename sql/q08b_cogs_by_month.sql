-- Q8b. Is COGS per case rising, and is it materials or conversion?
WITH base AS (
    SELECT substr(p.date, 1, 7) AS month, p.cases_good,
           p.cases_produced * k.materials_cost_per_case * mi.materials_price_index AS materials_cost,
           p.scheduled_min / 60.0 * pl.conversion_cost_per_sched_hr                AS conversion_cost
    FROM production_log p
    JOIN lines l ON l.line_id = p.line_id
    JOIN plants pl ON pl.plant = l.plant
    JOIN skus k ON k.sku_id = p.sku_id
    JOIN materials_price_index mi ON mi.month = substr(p.date, 1, 7)
)
SELECT month,
       ROUND(SUM(materials_cost) / SUM(cases_good), 2)                 AS materials_per_case,
       ROUND(SUM(conversion_cost) / SUM(cases_good), 2)                AS conversion_per_case,
       ROUND((SUM(materials_cost) + SUM(conversion_cost)) / SUM(cases_good), 2) AS cogs_per_case
FROM base
GROUP BY month
ORDER BY month;
