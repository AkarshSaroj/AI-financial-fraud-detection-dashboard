-- 08 | Are new accounts riskier than old ones?
-- Account age = D1, assumed to be days since the account's first transaction. Within a customer it only
-- grows, so "first day" does not depend on when our data starts.
-- As in 07, "no earlier fraud" removes the effect of Vesta labelling linked later transactions as fraud.
WITH aged AS (
    SELECT *, CASE WHEN account_age_days IS NULL THEN '6. unknown'
                   WHEN account_age_days = 0     THEN '1. first day'
                   WHEN account_age_days <= 7    THEN '2. 1-7 days'
                   WHEN account_age_days <= 30   THEN '3. 8-30 days'
                   WHEN account_age_days <= 180  THEN '4. 31-180 days'
                   ELSE                               '5. over 180 days' END AS account_age
    FROM base
)
SELECT account_age,
       count(*)                                                       AS transactions,
       sum(is_fraud)                                                  AS fraud,
       round(100 * avg(is_fraud), 2)                                  AS fraud_rate_pct,
       round(sum(fraud_inr) / 1e5, 1)                                 AS fraud_lakh_inr,
       round(100 * sum(fraud_inr) / sum(sum(fraud_inr)) OVER (), 1)   AS share_of_fraud_value_pct,
       count(*) FILTER (NOT had_fraud_before)                         AS transactions_no_earlier_fraud,
       round(100 * avg(is_fraud) FILTER (NOT had_fraud_before), 2)    AS fraud_rate_no_earlier_fraud_pct,
       sum(is_fraud) FILTER (NOT had_fraud_before)                    AS first_frauds
FROM aged
GROUP BY account_age
HAVING count(*) >= getvariable('min_segment')
ORDER BY account_age;
