-- 03_mean_median_gap.sql
-- Mean vs median gap by state for 2025 (real USD).
-- Positive gap => right-skewed distribution (high-salary tail).
-- Concepts: pivot long->wide via MAX(CASE WHEN...); aggregations after GROUP BY.

WITH pivoted AS (
    SELECT
        year,
        state_code,
        area_title,
        MAX(CASE WHEN measure = 'a_median' THEN real_estimate_2025 END) AS real_median,
        MAX(CASE WHEN measure = 'a_mean'   THEN real_estimate_2025 END) AS real_mean
    FROM v_real_salary_by_state
    WHERE measure IN ('a_median', 'a_mean')
      AND value_status = 'ok'
    GROUP BY year, state_code, area_title
)
SELECT
    year,
    state_code,
    area_title,
    ROUND(real_median, 0) AS real_median_2025,
    ROUND(real_mean, 0)   AS real_mean_2025,
    ROUND(
        100.0 * (real_mean - real_median) / real_median,
        2
    ) AS mean_minus_median_pct
FROM pivoted
WHERE year = 2025
  AND real_median IS NOT NULL
  AND real_mean IS NOT NULL
ORDER BY mean_minus_median_pct DESC
LIMIT 10;