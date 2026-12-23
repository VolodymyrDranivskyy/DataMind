-- 07_education_correlation.sql
-- Relationship between state-level higher education share and Data Scientist real wages (2025).

SELECT
    dg.state_code,
    dg.area_title,
    fe.bachelor_share,
    fe.master_plus_share,
    fe.bachelor_plus_share,
    v.real_estimate_2025 AS real_median_2025
FROM fact_education fe
JOIN dim_geography dg ON dg.geography_id = fe.geography_id
JOIN v_real_salary_by_state v
  ON v.state_code = dg.state_code
 AND v.year = 2025
 AND v.measure = 'a_median'
 AND v.real_estimate_2025 IS NOT NULL
WHERE fe.date_id = 2023
ORDER BY fe.bachelor_plus_share DESC;