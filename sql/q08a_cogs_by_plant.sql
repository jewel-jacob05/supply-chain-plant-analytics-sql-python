-- Q8a. Cost of goods sold per good case by plant: materials and conversion.
-- Materials are charged on cases produced (scrap uses material) and scaled by the monthly price index.
-- Conversion = labour + overhead per scheduled hour, spread over good cases.
WITH base AS (
    SELECT l.plant, p.cases_good,
           p.cases_produced * k.materials_cost_per_case * mi.materials_price_index AS materials_cost,
           p.scheduled_min / 60.0 * pl.conversion_cost_per_sched_hr                AS conversion_cost
    FROM production_log p
    JOIN lines l ON l.line_id = p.line_id
    JOIN plants pl ON pl.plant = l.plant
    JOIN skus k ON k.sku_id = p.sku_id
    JOIN materials_price_index mi ON mi.month = substr(p.date, 1, 7)
)
SELECT plant,
       ROUND(SUM(cases_good))                                           AS good_cases,
       ROUND(SUM(materials_cost) / SUM(cases_good), 2)                  AS materials_per_case,
       ROUND(SUM(conversion_cost) / SUM(cases_good), 2)                 AS conversion_per_case,
       ROUND((SUM(materials_cost) + SUM(conversion_cost)) / SUM(cases_good), 2) AS cogs_per_case
FROM base
GROUP BY plant
ORDER BY plant;
