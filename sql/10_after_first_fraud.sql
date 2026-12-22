-- 10 | After a customer's first fraud, how long does fraud continue?
-- Only first frauds in the train period, so everyone has at least 36 days of follow-up.
-- Caution: Vesta labels later linked transactions as fraud too, so part of this pattern comes from the labelling rule.
WITH first_fraud AS (
    SELECT customer_id, min(TransactionDT) AS first_fraud_time
    FROM history
    WHERE is_fraud = 1
    GROUP BY customer_id
    HAVING min(day) <= getvariable('train_last_day')
),
afterwards AS (
    SELECT f.customer_id, h.is_fraud, h.fraud_inr,
           (h.TransactionDT - f.first_fraud_time) / 86400.0 AS days_after
    FROM first_fraud f
    JOIN history h ON h.customer_id = f.customer_id AND h.TransactionDT > f.first_fraud_time
    WHERE h.TransactionDT <= f.first_fraud_time + 36 * 86400
)
SELECT CASE WHEN days_after <= 1  THEN '1. within 1 day'
            WHEN days_after <= 7  THEN '2. days 2-7'
            WHEN days_after <= 14 THEN '3. days 8-14'
            ELSE                       '4. days 15-36' END                 AS time_after_first_fraud,
       (SELECT count(*) FROM first_fraud)                                  AS customers_with_fraud,
       count(DISTINCT customer_id) FILTER (is_fraud = 1)                   AS customers_with_more_fraud,
       count(*)                                                            AS transactions,
       sum(is_fraud)                                                       AS fraud,
       round(100 * avg(is_fraud), 1)                                       AS fraud_rate_pct,
       round(sum(fraud_inr) / 1e5, 1)                                      AS fraud_lakh_inr
FROM afterwards
GROUP BY 1
HAVING count(*) >= getvariable('min_segment')
ORDER BY 1;
