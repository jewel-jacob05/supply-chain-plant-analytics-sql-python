-- Q9. Inventory and service KPIs by SKU.
-- Days of supply = average ending inventory / average daily demand.
-- Turns (annualised) = demand over the period x 2 / average inventory (26 weeks x 2 = a year).
SELECT w.sku_id, k.sku_name,
       ROUND(AVG(w.ending_inventory_cases))                                           AS avg_inventory_cases,
       ROUND(AVG(w.ending_inventory_cases) / (AVG(w.demand_cases) / 7.0), 1)          AS avg_days_of_supply,
       ROUND(MIN(w.ending_inventory_cases) / (AVG(w.demand_cases) / 7.0), 1)          AS min_days_of_supply,
       ROUND(2.0 * SUM(w.demand_cases) / AVG(w.ending_inventory_cases), 1)            AS annual_turns,
       SUM(CASE WHEN w.shipped_cases < w.demand_cases THEN 1 ELSE 0 END)              AS short_weeks,
       ROUND(100.0 * SUM(w.shipped_cases) / SUM(w.demand_cases), 1)                   AS fill_rate_pct
FROM weekly_sku w JOIN skus k ON k.sku_id = w.sku_id
GROUP BY w.sku_id
ORDER BY avg_days_of_supply;
