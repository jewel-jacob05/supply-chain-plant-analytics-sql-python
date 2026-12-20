-- Q3b. Is any line getting worse? Unplanned downtime, first half versus second half of the period.
SELECT line_id,
       ROUND(100.0 * SUM(CASE WHEN week <= 13 THEN unplanned_min END) /
                     SUM(CASE WHEN week <= 13 THEN scheduled_min END), 1) AS unplanned_pct_weeks_1_13,
       ROUND(100.0 * SUM(CASE WHEN week >  13 THEN unplanned_min END) /
                     SUM(CASE WHEN week >  13 THEN scheduled_min END), 1) AS unplanned_pct_weeks_14_26
FROM production_log
GROUP BY line_id
ORDER BY line_id;
