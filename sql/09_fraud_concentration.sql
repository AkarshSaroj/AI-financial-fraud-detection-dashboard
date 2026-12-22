-- 09 | Is fraud value spread out, or caused by a few customers?
WITH fraud_customers AS (
    SELECT customer_id, sum(fraud_inr) AS fraud_inr, sum(is_fraud) AS fraud
    FROM base
    GROUP BY customer_id
    HAVING sum(is_fraud) > 0
),
ranked AS (
    SELECT *, percent_rank() OVER (ORDER BY fraud_inr DESC) AS position   -- 0 = highest fraud value
    FROM fraud_customers
),
cut_offs AS (
    SELECT unnest([0.01, 0.05, 0.10, 0.20, 0.50, 1.00]) AS top_share
)
SELECT 'top ' || CAST(100 * top_share AS INT) || '%'                   AS customers_with_fraud,
       count(*)                                                       AS customers,
       sum(fraud)                                                     AS fraud_transactions,
       round(sum(fraud_inr) / 1e5, 1)                                 AS fraud_lakh_inr,
       round(100 * sum(fraud_inr) / (SELECT sum(fraud_inr) FROM ranked), 1) AS share_of_fraud_value_pct,
       round(100.0 * sum(fraud) / (SELECT sum(fraud) FROM ranked), 1)       AS share_of_fraud_count_pct
FROM ranked JOIN cut_offs ON position <= top_share
GROUP BY top_share
ORDER BY top_share;
