-- Q4. OEE by line = Availability x Performance x Quality.
-- Planned stops (breaks, sanitation, planned maintenance) are excluded from planned production time.
-- Changeovers and unplanned stops count as availability losses.
WITH a AS (
    SELECT line_id,
           SUM(run_min)                                   AS run_min,
           SUM(scheduled_min - planned_stop_min)          AS planned_production_min,
           SUM(cases_produced)                            AS produced,
           SUM(run_min * std_rate_cases_per_min)          AS ideal_cases_in_run_time,
           SUM(cases_good)                                AS good
    FROM production_log
    GROUP BY line_id
)
SELECT line_id,
       ROUND(100.0 * run_min / planned_production_min, 1)                          AS availability_pct,
       ROUND(100.0 * produced / ideal_cases_in_run_time, 1)                        AS performance_pct,
       ROUND(100.0 * good / produced, 1)                                           AS quality_pct,
       ROUND(100.0 * (1.0 * run_min / planned_production_min)
                   * (produced / ideal_cases_in_run_time)
                   * (1.0 * good / produced), 1)                                   AS oee_pct
FROM a
ORDER BY line_id;
