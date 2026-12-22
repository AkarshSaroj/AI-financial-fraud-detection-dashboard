-- 04 | Do email domains matter? (purchaser and recipient)
-- 'missing' is a real group: many transactions have no recipient.
WITH labelled AS (
    SELECT 'purchaser email' AS segment_type, purchaser_email AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'recipient email' AS segment_type, recipient_email AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'email match' AS segment_type, CASE WHEN 'missing' IN (purchaser_email, recipient_email) THEN 'one or both missing'
                WHEN purchaser_email = recipient_email THEN 'same domain' ELSE 'different domains' END AS segment, is_fraud, fraud_inr FROM base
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
