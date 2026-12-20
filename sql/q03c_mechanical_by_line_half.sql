-- Q3c. Drill into mechanical breakdowns by line and half of the period.
SELECT d.line_id,
       CASE WHEN p.week <= 13 THEN 'weeks 1-13' ELSE 'weeks 14-26' END AS period,
       COUNT(*)                     AS breakdowns,
       SUM(d.minutes)               AS minutes
FROM downtime_events d
JOIN production_log p ON p.log_id = d.log_id
WHERE d.reason = 'Mechanical breakdown'
GROUP BY d.line_id, period
ORDER BY d.line_id, period;
