-- 01 | How do fraud rate and fraud value move week by week?
-- Weeks that are cut by the start or end of a period have fewer than 7 days (see "days").
WITH weekly AS (
    SELECT split, week,
           count(DISTINCT day) AS days,
           count(*)            AS transactions,
           sum(is_fraud)       AS fraud,
           sum(amount_inr)     AS total_inr,
           sum(fraud_inr)      AS fraud_inr
    FROM base
    GROUP BY split, week
)
SELECT split, week, days, transactions, fraud,
       round(100.0 * fraud / transactions, 2)    AS fraud_rate_pct,
       round(fraud_inr / 1e5, 1)                 AS fraud_lakh_inr,
       round(100 * fraud_inr / total_inr, 2)     AS fraud_value_pct,
       -- average of this week and the 3 weeks before it, within the same period
       round(100.0 * sum(fraud) OVER last_4_weeks / sum(transactions) OVER last_4_weeks, 2) AS fraud_rate_4wk_pct
FROM weekly
WINDOW last_4_weeks AS (PARTITION BY split ORDER BY week ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
ORDER BY week;
