-- Q2. Where does scheduled time go? Planned versus unplanned losses.
-- Stakeholder: Operations director. "We schedule 8 hours a shift. How much is real run time?"
SELECT * FROM (
SELECT line_id,
       SUM(scheduled_min)                                                   AS scheduled_min,
       SUM(planned_stop_min)                                                AS planned_stops_min,
       SUM(changeover_min)                                                  AS changeover_min,
       SUM(unplanned_min)                                                   AS unplanned_min,
       SUM(run_min)                                                         AS run_min,
       ROUND(100.0 * SUM(planned_stop_min) / SUM(scheduled_min), 1)         AS planned_stops_pct,
       ROUND(100.0 * SUM(changeover_min)   / SUM(scheduled_min), 1)         AS changeover_pct,
       ROUND(100.0 * SUM(unplanned_min)    / SUM(scheduled_min), 1)         AS unplanned_pct,
       ROUND(100.0 * SUM(run_min)          / SUM(scheduled_min), 1)         AS run_pct
FROM production_log
GROUP BY line_id
UNION ALL
SELECT 'Network',
       SUM(scheduled_min), SUM(planned_stop_min), SUM(changeover_min), SUM(unplanned_min), SUM(run_min),
       ROUND(100.0 * SUM(planned_stop_min) / SUM(scheduled_min), 1),
       ROUND(100.0 * SUM(changeover_min)   / SUM(scheduled_min), 1),
       ROUND(100.0 * SUM(unplanned_min)    / SUM(scheduled_min), 1),
       ROUND(100.0 * SUM(run_min)          / SUM(scheduled_min), 1)
FROM production_log
) ORDER BY CASE WHEN line_id = 'Network' THEN 1 ELSE 0 END, line_id;
