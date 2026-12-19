-- 02_rolling_employment.sql
-- 3-year rolling average of employment per state.
-- Concepts: AVG() OVER with explicit ROWS BETWEEN 2 PRECEDING AND CURRENT ROW;
-- COUNT(employment) OVER same frame to see how many years are actually in the window.

WITH emp AS (
    SELECT
        fe.date_id AS year,
        dg.state_code,
        dg.area_title,
        fe.employment
    FROM fact_employment fe
    JOIN dim_geography dg
        ON dg.geography_id = fe.geography_id
    JOIN dim_occupation do
        ON do.occupation_id = fe.occupation_id
    WHERE fe.value_status = 'ok'
      AND do.occ_code = '15-2051'
)
SELECT
    state_code,
    area_title,
    year,
    employment,
    ROUND(
        AVG(employment) OVER (
            PARTITION BY state_code
            ORDER BY year
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ),
        0
    ) AS rolling_3yr_emp,
    COUNT(employment) OVER (
        PARTITION BY state_code
        ORDER BY year
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS years_in_window
FROM emp
WHERE state_code IN ('WA', 'CA', 'NY', 'TX')
ORDER BY state_code, year;