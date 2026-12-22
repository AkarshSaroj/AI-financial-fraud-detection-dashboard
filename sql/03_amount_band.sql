-- 03 | Is fraud concentrated in small or large payments?
WITH banded AS (
    SELECT is_fraud, amount_inr, fraud_inr,
           CASE WHEN amount_inr <  1000 THEN '1. under Rs 1,000'
                WHEN amount_inr <  2500 THEN '2. Rs 1,000-2,500'
                WHEN amount_inr <  5000 THEN '3. Rs 2,500-5,000'
                WHEN amount_inr < 10000 THEN '4. Rs 5,000-10,000'
                WHEN amount_inr < 25000 THEN '5. Rs 10,000-25,000'
                WHEN amount_inr < 50000 THEN '6. Rs 25,000-50,000'
                ELSE                         '7. Rs 50,000 and over' END AS amount_band
    FROM base
)
SELECT amount_band,
       count(*)                                                     AS transactions,
       sum(is_fraud)                                                AS fraud,
       round(100 * avg(is_fraud), 2)                                AS fraud_rate_pct,
       round(sum(fraud_inr) / 1e5, 1)                               AS fraud_lakh_inr,
       round(100 * sum(fraud_inr) / sum(sum(fraud_inr)) OVER (), 1) AS share_of_fraud_value_pct,
       round(100.0 * sum(is_fraud) / sum(sum(is_fraud)) OVER (), 1) AS share_of_fraud_count_pct
FROM banded
GROUP BY amount_band
HAVING count(*) >= getvariable('min_segment')
ORDER BY amount_band;
