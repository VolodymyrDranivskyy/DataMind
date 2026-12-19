-- 05_state_vs_national.sql
-- Compare each state's real median to an employment-weighted national proxy
-- computed via window aggregate (no GROUP BY collapses rows).
-- Concepts: SUM(...) OVER (PARTITION BY year); NULLIF to guard division by zero.

WITH state_real AS (
    SELECT
        year,
        state_code,
        area_title,
        real_estimate_2025 AS real_median
    FROM v_real_salary_by_state
    WHERE measure = 'a_median'
      AND real_estimate_2025 IS NOT NULL
),
with_emp AS (
    SELECT
        sr.*,
        (
            SELECT fe.employment
            FROM fact_employment fe
            JOIN dim_geography dg ON dg.geography_id = fe.geography_id
            JOIN dim_occupation do ON do.occupation_id = fe.occupation_id
            WHERE dg.state_code = sr.state_code
              AND fe.date_id = sr.year
              AND fe.value_status = 'ok'
              AND do.occ_code = '15-2051'
        ) AS employment
    FROM state_real sr
),
with_proxy AS (
    SELECT
        *,
        SUM(real_median * COALESCE(employment, 0)) OVER (PARTITION BY year) AS sum_weighted,
        SUM(COALESCE(employment, 0))               OVER (PARTITION BY year) AS sum_weights
    FROM with_emp
),
computed AS (
    SELECT
        year,
        state_code,
        area_title,
        real_median,
        sum_weighted / NULLIF(sum_weights, 0) AS proxy
    FROM with_proxy
)
SELECT
    year,
    state_code,
    area_title,
    ROUND(real_median, 0) AS real_median_2025,
    ROUND(proxy, 0)       AS national_proxy_2025,
    ROUND(
        100.0 * (real_median - proxy) / proxy,
        2
    ) AS vs_proxy_pct
FROM computed
WHERE year = 2025
ORDER BY vs_proxy_pct DESC
LIMIT 15;