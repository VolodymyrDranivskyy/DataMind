-- 01_rank_dynamics.sql
-- Ranking of states by real median (2025 USD) within each year,
-- then LAG() over rank to see who moved up/down vs previous year.
-- Concepts: RANK() PARTITION BY year; LAG() over rank; nested CTE.

WITH yearly_rank AS (
    SELECT
        year,
        state_code,
        area_title,
        real_estimate_2025 AS real_median,
        RANK() OVER (
            PARTITION BY year
            ORDER BY real_estimate_2025 DESC
        ) AS rnk,
        COUNT(*) OVER (PARTITION BY year) AS n_states
    FROM v_real_salary_by_state
    WHERE measure = 'a_median'
      AND real_estimate_2025 IS NOT NULL
),
paired AS (
    SELECT
        year,
        state_code,
        area_title,
        real_median,
        rnk,
        n_states,
        LAG(rnk)  OVER (PARTITION BY state_code ORDER BY year) AS prev_rnk,
        LAG(year) OVER (PARTITION BY state_code ORDER BY year) AS prev_year
    FROM yearly_rank
)
SELECT
    year,
    state_code,
    area_title,
    ROUND(real_median, 0) AS real_median_2025,
    prev_rnk,
    rnk,
    rnk - prev_rnk AS rank_delta
FROM paired
WHERE year = 2025
  AND prev_year = 2024
ORDER BY ABS(rnk - prev_rnk) DESC, rnk
LIMIT 15;