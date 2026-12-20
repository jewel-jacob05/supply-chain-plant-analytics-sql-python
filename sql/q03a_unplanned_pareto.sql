-- Q3a. What causes the unplanned downtime? (Pareto)
-- Stakeholder: Maintenance and reliability lead.
WITH r AS (
    SELECT reason, SUM(minutes) AS minutes, COUNT(*) AS events
    FROM downtime_events
    WHERE category = 'Unplanned stop'
    GROUP BY reason
)
SELECT reason,
       minutes,
       events,
       ROUND(1.0 * minutes / events, 1)                                    AS avg_minutes_per_event,
       ROUND(100.0 * minutes / SUM(minutes) OVER (), 1)                    AS pct_of_unplanned,
       ROUND(100.0 * SUM(minutes) OVER (ORDER BY minutes DESC)
                   / SUM(minutes) OVER (), 1)                              AS cumulative_pct
FROM r
ORDER BY minutes DESC;
