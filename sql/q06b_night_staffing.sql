-- Q6b. Which unplanned causes are worse at night?
SELECT reason,
       ROUND(1.0 * SUM(CASE WHEN shift = 'Night' THEN minutes END) / 1.0
             / (SELECT COUNT(*) FROM production_log WHERE shift = 'Night'), 2) AS min_per_night_shift,
       ROUND(1.0 * SUM(CASE WHEN shift = 'Day' THEN minutes END) / 1.0
             / (SELECT COUNT(*) FROM production_log WHERE shift = 'Day'), 2)   AS min_per_day_shift
FROM downtime_events
WHERE category = 'Unplanned stop'
GROUP BY reason
ORDER BY min_per_night_shift - min_per_day_shift DESC;
