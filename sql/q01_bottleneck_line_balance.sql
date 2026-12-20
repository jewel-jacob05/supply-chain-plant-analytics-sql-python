-- Q1. Which stage is the bottleneck on each line, and how balanced is the line?
-- Stakeholder: Plant manager. "Where do we get the most output for the least spend?"
WITH ranked AS (
    SELECT line_id, stage, rated_cases_per_min,
           ROW_NUMBER() OVER (PARTITION BY line_id ORDER BY rated_cases_per_min) AS rn
    FROM stages
)
SELECT b.line_id,
       l.plant,
       b.stage                        AS bottleneck_stage,
       b.rated_cases_per_min          AS bottleneck_rate,
       n.stage                        AS next_slowest_stage,
       n.rated_cases_per_min          AS next_slowest_rate,
       ROUND(100.0 * (n.rated_cases_per_min - b.rated_cases_per_min) / b.rated_cases_per_min, 1)
                                      AS max_gain_if_bottleneck_fixed_pct,
       ROUND(100.0 * b.rated_cases_per_min /
             (SELECT AVG(rated_cases_per_min) FROM stages s WHERE s.line_id = b.line_id), 1)
                                      AS balance_pct_of_average_stage
FROM ranked b
JOIN ranked n ON n.line_id = b.line_id AND n.rn = 2
JOIN lines  l ON l.line_id = b.line_id
WHERE b.rn = 1
ORDER BY b.line_id;
