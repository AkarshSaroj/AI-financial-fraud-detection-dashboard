-- 13 | Is "fraud starts on the first day" real, or caused by how we build the customer ID?
-- The ID uses D1 (account age), so the finding is repeated with keys that do not use D1 at all.
-- Then: is the risk about a new account, or about a customer we have not seen before?
WITH keyed AS (
    SELECT 'estimated ID, all'                 AS customer_key, customer_id AS key, * FROM transactions
    UNION ALL
    SELECT 'estimated ID, without fallback IDs', customer_id, * FROM transactions WHERE id_method = 'card_address_start'
    UNION ALL
    SELECT 'card code card1 only (no D1)', CAST(card1 AS VARCHAR), * FROM transactions
    UNION ALL
    SELECT 'card code + billing area (no D1)', card1 || '_' || addr1, * FROM transactions WHERE addr1 IS NOT NULL
),
ordered AS (
    SELECT customer_key, split, isFraud, D1,
           coalesce(max(isFraud) OVER (PARTITION BY customer_key, key ORDER BY TransactionDT, TransactionID
                                       ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS earlier_fraud
    FROM keyed
    WHERE day <= getvariable('last_day')
),
part_1 AS (
    SELECT customer_key AS check_name,
           count(*) FILTER (isFraud = 1 AND earlier_fraud = 0)                                     AS first_frauds,
           round(100.0 * count(*) FILTER (isFraud = 1 AND earlier_fraud = 0 AND D1 = 0)
                 / count(*) FILTER (isFraud = 1 AND earlier_fraud = 0), 1)                         AS pct_first_frauds_on_day_0,
           round(100.0 * count(*) FILTER (D1 = 0) / count(*), 1)                                   AS pct_all_transactions_on_day_0
    FROM ordered WHERE split IN ('train', 'validation')
    GROUP BY customer_key
),
part_2 AS (   -- days 1-30 left out, because everyone is "first seen" at the start of the data
    SELECT CASE WHEN account_age_days = 0 THEN 'account day 0' ELSE 'older account' END
           || CASE WHEN txn_number = 1 THEN ', first time seen in data' ELSE ', seen before' END AS check_name,
           count(*) AS transactions_no_earlier_fraud, round(100 * avg(is_fraud), 2) AS fraud_rate_pct
    FROM base WHERE day > 30 AND NOT had_fraud_before AND account_age_days IS NOT NULL
    GROUP BY 1
)
SELECT * FROM part_1 FULL JOIN part_2 USING (check_name)
ORDER BY first_frauds DESC NULLS LAST, fraud_rate_pct DESC;
