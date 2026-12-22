-- 11 | How would simple rules from these findings perform?
-- Rules were picked using the train period, then checked on validation. Some segments were seen on both periods
-- in files 02-08, so validation is a stability check. The fair test is the final test period, in the baseline step.
WITH flags AS (
    SELECT split, is_fraud, fraud_inr,
           product = 'C' AND card_type = 'credit'                                        AS r1,
           account_age_days <= 7 AND card_type = 'credit' AND amount_inr >= 25000        AS r2,
           relative_hour BETWEEN 5 AND 10
               AND purchaser_email = recipient_email AND purchaser_email <> 'missing'    AS r3,
           product IN ('H', 'R') AND device_type = 'mobile'
               AND purchaser_email = recipient_email AND purchaser_email <> 'missing'    AS r4,
           previous_24h >= 5                                                             AS r5
    FROM base
),
rules AS (
    SELECT split, is_fraud, fraud_inr, 'R1 product C on a credit card' AS rule, coalesce(r1, false) AS flagged FROM flags
    UNION ALL SELECT split, is_fraud, fraud_inr, 'R2 account up to 7 days old, credit card, Rs 25,000 or more', coalesce(r2, false) FROM flags
    UNION ALL SELECT split, is_fraud, fraud_inr, 'R3 relative hours 5-10, same email domain on both sides', r3 FROM flags
    UNION ALL SELECT split, is_fraud, fraud_inr, 'R4 product H or R on mobile, same email domain on both sides', r4 FROM flags
    UNION ALL SELECT split, is_fraud, fraud_inr, 'R5 five or more earlier payments in 24h', r5 FROM flags
    UNION ALL SELECT split, is_fraud, fraud_inr, 'Any of R1-R4', coalesce(r1 OR r2 OR r3 OR r4, false) FROM flags
)
SELECT rule, split,
       count(*) FILTER (flagged)                                                       AS flagged,
       round(100.0 * count(*) FILTER (flagged) / count(*), 1)                          AS flagged_pct,
       round(100 * avg(is_fraud) FILTER (flagged), 1)                                  AS fraud_among_flagged_pct,
       round(100.0 * sum(is_fraud) FILTER (flagged) / sum(is_fraud), 1)                AS fraud_caught_pct,
       round(100 * sum(fraud_inr) FILTER (flagged) / sum(fraud_inr), 1)                AS fraud_value_caught_pct,
       round(100.0 * count(*) FILTER (flagged AND is_fraud = 0) / count(*) FILTER (is_fraud = 0), 1) AS genuine_flagged_pct
FROM rules
GROUP BY rule, split
ORDER BY rule LIKE 'Any%', rule, split;
