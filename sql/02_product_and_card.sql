-- 02 | Which products and cards have the most fraud?
-- Product codes are Vesta's own; their meaning is not disclosed.
WITH labelled AS (
    SELECT 'product' AS segment_type, product AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'card network' AS segment_type, card_network AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'card type' AS segment_type, card_type AS segment, is_fraud, fraud_inr FROM base
    UNION ALL
    SELECT 'product + card type' AS segment_type, product || ' / ' || card_type AS segment, is_fraud, fraud_inr FROM base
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
