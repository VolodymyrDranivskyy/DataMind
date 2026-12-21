-- 06_trend_with_crosswalk.sql
-- 2019-2020: source_occ_code=15-2098 (broader_proxy, confidence=0.6)
-- 2021-2025: source_occ_code=15-2051 (exact, confidence=1.0)
-- Shows how comparability flag changes across the 7-year series.

SELECT
    year,
    source_occ_code,
    mapping_method,
    mapping_confidence,
    COUNT(*) AS n_states,
    ROUND(AVG(real_estimate_2025), 0) AS avg_state_real_median_2025,
    ROUND(MIN(real_estimate_2025), 0) AS min_state_real_median_2025,
    ROUND(MAX(real_estimate_2025), 0) AS max_state_real_median_2025
FROM v_real_salary_by_state
WHERE measure = 'a_median'
  AND real_estimate_2025 IS NOT NULL
GROUP BY year, source_occ_code, mapping_method, mapping_confidence
ORDER BY year;