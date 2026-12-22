-- 07 | Are several quick transactions by one customer a warning sign?
-- Counts only EARLIER transactions, so the signal would be available at payment time.
-- Vesta labels later transactions linked to a reported fraud as fraud too. So each row is also split by
-- whether the customer already had a fraud: "no earlier fraud" shows the signal without that effect.
WITH windows AS (
    SELECT '1 hour'   AS time_window, previous_1h  AS previous, is_fraud, had_fraud_before FROM base
    UNION ALL
    SELECT '24 hours' AS time_window, previous_24h AS previous, is_fraud, had_fraud_before FROM base
)
SELECT time_window,
       CASE WHEN previous >= 5 THEN '5 or more' WHEN previous >= 3 THEN '3-4'
            ELSE CAST(previous AS VARCHAR) END                          AS previous_transactions,
       count(*)                                                         AS transactions,
       sum(is_fraud)                                                    AS fraud,
       round(100 * avg(is_fraud), 2)                                    AS fraud_rate_pct,
       count(*) FILTER (NOT had_fraud_before)                           AS transactions_no_earlier_fraud,
       round(100 * avg(is_fraud) FILTER (NOT had_fraud_before), 2)      AS fraud_rate_no_earlier_fraud_pct
FROM windows
GROUP BY ALL
HAVING count(*) >= getvariable('min_segment')
ORDER BY time_window, min(previous);
