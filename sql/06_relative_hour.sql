-- 06 | Does fraud vary through the day?
-- relative_hour is hours since the start of each 24-hour block. It is NOT a confirmed local clock time.
SELECT relative_hour,
       count(*)                       AS transactions,
       sum(is_fraud)                  AS fraud,
       round(100 * avg(is_fraud), 2)  AS fraud_rate_pct,
       round(sum(fraud_inr) / 1e5, 1) AS fraud_lakh_inr,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1)           AS share_of_transactions_pct,
       round(100.0 * sum(is_fraud) / sum(sum(is_fraud)) OVER (), 1) AS share_of_fraud_pct
FROM base
GROUP BY relative_hour
HAVING count(*) >= getvariable('min_segment')
ORDER BY relative_hour;
