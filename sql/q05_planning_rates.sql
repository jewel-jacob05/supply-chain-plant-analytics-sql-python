-- Q5. Which rate should capacity planning use? Nameplate, long-term or short-term?
-- Good cases per scheduled hour: nameplate = bottleneck speed x 60, long-term = all 26 weeks,
-- short-term = last 4 weeks.
WITH bn AS (SELECT line_id, MIN(rated_cases_per_min) * 60.0 AS nameplate_cases_per_hr FROM stages GROUP BY line_id),
lt AS (SELECT line_id, SUM(cases_good) / (SUM(scheduled_min) / 60.0) AS lt_rate FROM production_log GROUP BY line_id),
st AS (SELECT line_id, SUM(cases_good) / (SUM(scheduled_min) / 60.0) AS st_rate
       FROM production_log WHERE week >= 23 GROUP BY line_id)
SELECT bn.line_id,
       ROUND(bn.nameplate_cases_per_hr)                                     AS nameplate_cases_per_hr,
       ROUND(lt.lt_rate)                                                    AS long_term_cases_per_hr,
       ROUND(st.st_rate)                                                    AS short_term_cases_per_hr,
       ROUND(100.0 * lt.lt_rate / bn.nameplate_cases_per_hr, 1)             AS long_term_pct_of_nameplate,
       ROUND(100.0 * (st.st_rate - lt.lt_rate) / lt.lt_rate, 1)             AS short_vs_long_pct,
       ROUND(lt.lt_rate * 120)                                              AS weekly_capacity_long_term,
       ROUND(st.st_rate * 120)                                              AS weekly_capacity_short_term
FROM bn JOIN lt USING (line_id) JOIN st USING (line_id)
ORDER BY bn.line_id;
