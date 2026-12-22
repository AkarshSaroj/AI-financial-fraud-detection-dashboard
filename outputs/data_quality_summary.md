# Data quality summary

Real card transactions from Vesta (IEEE-CIS Fraud Detection, Kaggle), framed for the fictional company
"Zuvopay". Checks: `scripts/02_data_quality.py`. Charts: `notebooks/03_data_quality.ipynb`.
Full tables: `outputs/data_quality/`.

## The data

| File | Rows | Columns |
|---|---:|---:|
| train_transaction | 590,540 | 394 |
| train_identity | 144,233 | 41 |
| test_transaction | 506,691 | 393 |
| test_identity | 141,907 | 41 |

- **Fraud:** 20,663 of the 590,540 labelled transactions (3.50%).
- **Identity data** (device, browser, network) exists for 24.4% of labelled and 28.0% of Kaggle test transactions.
- **Time range:** labelled file day 1-182, Kaggle test file day 213-395, with 30 days of no data between them.
  The start date is not disclosed, so all days, weeks, months and hours in this project are **relative**.
- **Kaggle's test file has no labels.** It is used only to check drift, never to measure performance.
- The database matches the raw files on row counts, identity matches and total amount (USD 79,738,949 labelled).

## Findings and how each is handled

| # | Finding | How it is handled |
|---|---|---|
| 1 | No repeated transaction IDs. 3 rows are identical to another row in every other column. | Kept: too few to matter. |
| 2 | 8,498 transactions repeat the same customer ID, product and amount within 60 seconds. | Kept: they may be retries or several items. Used as a velocity signal, not treated as errors. |
| 3 | Missing data is normal: R_emaildomain 77%, dist2 94%, DeviceType 76%, half of the D columns over 52%. | Not filled with averages. LightGBM handles missing values, and "missing" can itself be a signal. |
| 4 | The first 30 days are different. Identity data exists for 43% of transactions (18-21% later), D15 is missing for 34% (8-14% later), and fraud is 2.5% (3.5-4.0% later). | Kept, but trends are not read from month 1. Test a model without month 1 before trusting it. |
| 5 | Amounts are all positive, median USD 69, 99th percentile USD 1,104. Two payments of USD 31,937 (same customer ID, same day, labelled genuine) are five times larger than the next highest. | Kept, since large payments matter most. Use amount bands or logs so these two do not dominate. |
| 6 | Product C: 90% of amounts have more than two decimals and 95% have no billing address. | Treated as its own segment. It may be converted foreign currency, but this is not confirmed. |
| 7 | 30 columns hold one value on over 99% of their filled rows. 49 column pairs correlate above 0.99. | Candidates to drop when features are chosen. No column is strictly constant. |
| 8 | Labelled vs Kaggle test drift: 36 columns large (PSI above 0.25), 58 moderate, 337 small. The largest are browser version (id_31), id_13, D11 and D15. | Avoid raw browser versions. Many others drift because they are missing less often later. Monitor these in the drift step. |
| 9 | Identity columns are named `id-01` in the test file and `id_01` in the train file. | Renamed to `id_01` in both. |

## Likely customer ID

There is no customer ID in the data, so one is rebuilt from the card, the billing area and the day the account
started. D1 behaves like "days since the account's first transaction", so **transaction day minus D1** stays
the same for one customer. Vesta only says that the D columns are time gaps, so this reading is an assumption.

| Case | Rule | Transactions |
|---|---|---:|
| Normal | card1 + addr1 + start day | 523,746 (88.7%) |
| No billing address (mostly product C) | card1 + purchaser email domain + start day | 65,525 (11.1%) |
| No D1 | Not linked: each transaction is its own ID | 1,269 (0.2%) |

**How good is it?**

- 226,823 IDs. 58% have one transaction, and these cover 22% of transactions. 137 IDs have over 50 transactions,
  and the largest has 1,414, which is unlikely to be one person.
- For normal IDs with 2+ transactions, 97-99.8% show only one value of card2, card5 and card6. These fields were
  not used to build the ID, but they describe the same card, so this is only partly independent evidence.
- Purchaser email is a tougher check: 74% of those IDs show one email domain. People can have several emails, but
  some IDs probably mix customers.
- For IDs without an address, email is part of the key, so its 100% consistency proves nothing. Treat these IDs as weaker.

**It is a likely customer, not a confirmed one.** Results should say "customer ID (estimated)".

## Fraud labels are linked inside an ID

Measured on days 1-138 only:

- If one transaction of an ID is fraud, another transaction of that ID is also fraud **76%** of the time. The base rate
  is 3.8%.
- 45% of IDs with any fraud are fraud on every transaction.

There is an official explanation. Vesta, the competition host,
[says](https://www.kaggle.com/competitions/ieee-fraud-detection/discussion/101203#588953) that a reported chargeback is
marked as fraud, and later transactions linked to it by user account, email or billing address are marked as fraud too. A
transaction is called genuine if nothing is reported within 120 days.

**What this means for evaluation:**

1. A random train/test split would put the same customer on both sides and inflate the results. This project splits by time.
2. Results must be shown separately for IDs seen and not seen in training.
3. Some "fraud" is fraud by link, not by its own chargeback. Repeat fraud on an ID is partly created by the labelling rule.
4. In real life, labels can take up to 120 days. The 14-day gaps here are a practical compromise for a six-month file, so
   results are likely somewhat better than a live system would see.

## Time split

| Period | Days | Transactions | Fraud | Fraud rate |
|---|---|---:|---:|---:|
| Train | 1-102 | 359,382 | 12,144 | 3.38% |
| Gap | 103-116 | 41,698 | 1,819 | 4.36% |
| Validation | 117-138 | 65,528 | 2,463 | 3.76% |
| Gap | 139-152 | 38,502 | 1,243 | 3.23% |
| Final test | 153-182 | 85,430 | 2,994 | 3.50% |

Train is 56% of the days rather than 60%, so that both gaps can be 14 days and validation still has three weeks.

**Were the customers already seen in training?**

| Period | ID status | Transactions | Share | Fraud |
|---|---|---:|---:|---:|
| Validation | New ID | 38,494 | 58.7% | 1,987 |
| Validation | Seen, no fraud in train | 26,180 | 40.0% | 13 |
| Validation | Seen, with fraud in train | 854 | 1.3% | 463 |
| Final test | New ID | 60,222 | 70.5% | 2,599 |
| Final test | Seen, no fraud in train | 24,512 | 28.7% | 41 |
| Final test | Seen, with fraud in train | 696 | 0.8% | 354 |

87% of final test fraud comes from new IDs, so **performance on new IDs is the number that matters most**.
The final test counts above are for sizing only. No fraud patterns from days 139-182 have been analysed. (An early look
at overall 30-day fraud rates did cover the whole labelled file.)
