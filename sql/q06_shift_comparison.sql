-- Q6. Is the night shift weaker? Compare shifts.
SELECT shift,
       ROUND(100.0 * SUM(unplanned_min) / SUM(scheduled_min), 1)                              AS unplanned_pct,
       ROUND(100.0 * SUM(run_min) / SUM(scheduled_min - planned_stop_min), 1)                 AS availability_pct,
       ROUND(100.0 * SUM(cases_produced) / SUM(run_min * std_rate_cases_per_min), 1)          AS performance_pct,
       ROUND(100.0 * SUM(cases_good) / SUM(cases_produced), 1)                                AS quality_pct,
       ROUND(100.0 * SUM(cases_good) / SUM((scheduled_min - planned_stop_min) * std_rate_cases_per_min), 1)
                                                                                              AS oee_pct,
       ROUND(SUM(cases_good) / (SUM(scheduled_min) / 60.0))                                   AS good_cases_per_scheduled_hr
FROM production_log
GROUP BY shift
ORDER BY CASE shift WHEN 'Day' THEN 1 WHEN 'Evening' THEN 2 ELSE 3 END;
