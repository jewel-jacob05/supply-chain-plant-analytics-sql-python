-- Q7. How much time do changeovers take, by type?
SELECT reason                           AS changeover_type,
       COUNT(*)                         AS changeovers,
       SUM(minutes)                     AS total_minutes,
       ROUND(AVG(minutes), 0)           AS avg_minutes,
       ROUND(100.0 * SUM(minutes) / (SELECT SUM(scheduled_min) FROM production_log), 2) AS pct_of_scheduled_time
FROM downtime_events
WHERE category = 'Changeover'
GROUP BY reason
ORDER BY total_minutes DESC;
