-- Q10. Forecast accuracy and bias: promotion weeks versus normal weeks.
-- Bias convention: forecast minus actual, as a percentage of actual. Positive = over-forecast.
SELECT CASE promo_flag WHEN 1 THEN 'Promotion weeks' ELSE 'Normal weeks' END AS week_type,
       COUNT(*)                                                                AS sku_weeks,
       ROUND(100.0 * SUM(ABS(forecast_cases - demand_cases)) / SUM(demand_cases), 1) AS wmape_pct,
       ROUND(100.0 * SUM(forecast_cases - demand_cases) / SUM(demand_cases), 1)      AS bias_pct
FROM weekly_sku
GROUP BY promo_flag
ORDER BY promo_flag;
