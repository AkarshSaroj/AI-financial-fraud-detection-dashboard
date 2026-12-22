-- 00_setup.sql | Shared tables for the fraud analysis (files 01-13). Creates TEMP tables only.
--
-- history = every transaction up to the end of the validation period (including the gap days), so that
--           "previous transactions" of a customer are counted correctly.
-- base    = the rows we report on: train and validation periods only.
-- The final test period is never read here.
--
-- Customer = ESTIMATED customer ID (card + billing area + account start day).
-- Days, weeks and hours are relative: the real start date is not disclosed.
-- Variables such as last_day and min_segment come from config/assumptions.yaml.

CREATE OR REPLACE TEMP TABLE history AS
SELECT
    TransactionID, customer_id, split, day, week, relative_hour, TransactionDT,
    isFraud                                  AS is_fraud,
    amount_inr,
    amount_inr * isFraud                     AS fraud_inr,
    ProductCD                                AS product,
    coalesce(card4, 'missing')               AS card_network,
    coalesce(card6, 'missing')               AS card_type,
    coalesce(P_emaildomain, 'missing')       AS purchaser_email,
    coalesce(R_emaildomain, 'missing')       AS recipient_email,
    coalesce(DeviceType, 'missing')          AS device_type,
    has_identity,
    D1                                       AS account_age_days,

    -- 1 = the customer's first transaction in the data, 2 = the second, ...
    row_number() OVER customer_in_order      AS txn_number,

    -- seconds since the same customer's previous transaction (NULL for the first one)
    TransactionDT - lag(TransactionDT) OVER customer_in_order AS seconds_since_previous,

    -- how many transactions the same customer made in the hour / 24 hours before this one
    count(*) OVER (PARTITION BY customer_id ORDER BY TransactionDT
                   RANGE BETWEEN 3600 PRECEDING AND CURRENT ROW) - 1  AS previous_1h,
    count(*) OVER (PARTITION BY customer_id ORDER BY TransactionDT
                   RANGE BETWEEN 86400 PRECEDING AND CURRENT ROW) - 1 AS previous_24h,

    -- did this customer already have a transaction labelled fraud? FOR ANALYSIS ONLY: labels arrive
    -- weeks later, so a live system would not know this at payment time.
    coalesce(max(isFraud) OVER (PARTITION BY customer_id ORDER BY TransactionDT, TransactionID
                                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) = 1 AS had_fraud_before
FROM transactions
WHERE day <= getvariable('last_day')
WINDOW customer_in_order AS (PARTITION BY customer_id ORDER BY TransactionDT, TransactionID);

CREATE OR REPLACE TEMP VIEW base AS
SELECT * FROM history WHERE split IN ('train', 'validation');

-- One row with the overall averages, used to compare each segment with the average.
CREATE OR REPLACE TEMP TABLE overall AS
SELECT avg(is_fraud) AS fraud_rate, sum(fraud_inr) AS fraud_inr FROM base;
