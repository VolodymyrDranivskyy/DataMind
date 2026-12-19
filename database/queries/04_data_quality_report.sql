-- 04_data_quality_report.sql
-- Suppressed share of fact_salary cells per year.
-- Concepts: conditional aggregation (SUM(CASE WHEN ...)),
-- COUNT(*) vs COUNT(estimate), NULL semantics.

SELECT
    date_id AS year,
    COUNT(*) AS total_rows,
    COUNT(estimate) AS non_null_rows,
    SUM(CASE WHEN value_status = 'suppressed' THEN 1 ELSE 0 END) AS suppressed_rows,
    SUM(CASE WHEN value_status = 'top_coded'  THEN 1 ELSE 0 END) AS top_coded_rows,
    ROUND(
        100.0 * SUM(CASE WHEN value_status = 'suppressed' THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS suppressed_pct
FROM fact_salary
GROUP BY date_id
ORDER BY date_id;