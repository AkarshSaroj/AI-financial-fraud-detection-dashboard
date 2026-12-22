-- 05 | Does having device and identity data go with more fraud?
-- Identity data is collected for some products only, so it is also shown within each product.
WITH labelled AS (
    SELECT 'device type' AS segment_type, device_type AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'identity record' AS segment_type, CASE WHEN has_identity THEN 'present' ELSE 'absent' END AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'product + identity' AS segment_type, product || ' / ' || CASE WHEN has_identity THEN 'present' ELSE 'absent' END AS segment, is_fraud, fraud_inr FROM base
)
SELECT segment_type, segment,
       count(*)                                                  AS transactions,
       sum(is_fraud)                                             AS fraud,
       round(100 * avg(is_fraud), 2)                             AS fraud_rate_pct,
       round(avg(is_fraud) / any_value(o.fraud_rate), 2)         AS times_average,
       round(sum(l.fraud_inr) / 1e5, 1)                          AS fraud_lakh_inr,
       round(100 * sum(l.fraud_inr) / any_value(o.fraud_inr), 1) AS share_of_fraud_value_pct
FROM labelled l CROSS JOIN overall o
GROUP BY segment_type, segment
HAVING count(*) >= getvariable('min_segment')     -- hide small, unreliable segments
ORDER BY segment_type, fraud_rate_pct DESC;
