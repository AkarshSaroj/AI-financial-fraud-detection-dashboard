-- 12 | Do the main patterns hold inside each product, or are they just product mix?
-- Example: mobile looks risky overall, but device data exists only for some products.
WITH patterns AS (
    SELECT product, is_fraud, 'credit card (vs debit)' AS pattern, card_type = 'credit' AS has_pattern
    FROM base WHERE card_type IN ('credit', 'debit')
    UNION ALL
    SELECT product, is_fraud, 'mobile (vs desktop)', device_type = 'mobile'
    FROM base WHERE device_type <> 'missing'
    UNION ALL
    SELECT product, is_fraud, 'same email domain (vs different)', purchaser_email = recipient_email
    FROM base WHERE purchaser_email <> 'missing' AND recipient_email <> 'missing'
    UNION ALL
    SELECT product, is_fraud, 'relative hours 5-10 (vs other hours)', relative_hour BETWEEN 5 AND 10
    FROM base
    UNION ALL
    SELECT product, is_fraud, 'first day of account (vs older)', account_age_days = 0
    FROM base WHERE account_age_days IS NOT NULL
)
SELECT pattern, product,
       count(*) FILTER (has_pattern)                       AS transactions_with,
       round(100 * avg(is_fraud) FILTER (has_pattern), 2)     AS fraud_rate_with_pct,
       count(*) FILTER (NOT has_pattern)                   AS transactions_without,
       round(100 * avg(is_fraud) FILTER (NOT has_pattern), 2) AS fraud_rate_without_pct
FROM patterns
GROUP BY pattern, product
HAVING count(*) FILTER (has_pattern) >= getvariable('min_segment')
   AND count(*) FILTER (NOT has_pattern) >= getvariable('min_segment')
ORDER BY pattern, product;
