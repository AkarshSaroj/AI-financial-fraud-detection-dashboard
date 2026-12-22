# SQL fraud insights: "Zuvopay"

*(Fictional company, real Vesta card transactions.)* Queries are in `sql/`, results in `outputs/sql_results/`.

**Scope:** train and validation periods only: 424,910 transactions, 14,607 of them fraud (3.44%). Fraud value is
**Rs 18.99 crore of Rs 513.0 crore (3.70%)**, at a fixed Rs 90 per USD. The final test period was not used.

**How to read this**
- "Customer" is an **estimated** ID (card + billing area + account start day), not a confirmed person.
- Hours, days and weeks are relative, because Vesta does not disclose the start date.
- These are associations, not causes. Segments under 200 transactions are hidden.
- **Labelling effect:** Vesta marks later transactions linked to a reported fraud as fraud too
  ([host reply](https://www.kaggle.com/competitions/ieee-fraud-detection/discussion/101203#588953)). Where this matters,
  rates are also shown for customers with no earlier fraud.

## Insights

### 1. Fraud mostly hits new customers; customers seen before with no fraud are very safe
87% of first frauds (5,517 of 6,322) fall on day zero of the account (D1 = 0). For context, 49% of **all** transactions
and 57% of all fraud also fall on day zero, so this is a strong skew, not an exclusive pattern. In products H and R
almost every account is on day zero, so the finding adds little there. In W, 37% of transactions but 81% of first
frauds are on day zero.

*Is it caused by how we build the ID?* No. It stays at 87-89% without the fallback IDs, and when customers are grouped by
card code (card1) only, without using D1 (`sql/13_first_fraud_check.sql`).

*Account age is not the whole story.* Leaving out customers with an earlier fraud and the first 30 days:

| | First time in our data | Seen before |
|---|---:|---:|
| Account day zero | 4.0% fraud | 2.0% |
| Older account | 2.2% | **0.06%** |

*Business meaning:* the clearest signal is that an older account with clean history here is almost never fraud. Those
customers should face little friction, and checks should go to new or unseen ones. "Clean" uses labels that arrive late,
so a live system would see a somewhat weaker effect.
*Candidate rule:* extra checks on new accounts when another risk sign is present. Day zero alone covers half of all
payments, so it cannot be used by itself.

### 2. Repeat payments look risky, but most of that is the labelling
With five or more earlier payments in 24 hours, 6.7% are fraud, against 2.5% with none. For customers **with no earlier
fraud**, the gap disappears: 1.2% against 1.7%.

*Business meaning:* a simple "many quick payments" rule would look good in a report but mostly finds customers already
hit by fraud. A live system would not know that yet, because fraud reports arrive weeks later.
*Candidate rule:* do not use payment speed alone. It is kept as rule R5 below only for comparison.

![Account age and velocity](figures/sql_04_age_and_velocity.png)

### 3. The riskiest product is not where most money is lost
Product C has the highest fraud rate (**11.1%**, 3.2 times the average) but 13% of fraud value. Product W has the lowest
rate (2.0%) but **64% of fraud value** (Rs 12.2 crore), because it is 73% of transactions.

*Business meaning:* a team that chases fraud rate would focus on C and miss most of the loss. Track both.
*Candidate rule:* separate thresholds by product.

![Products](figures/sql_02_product.png)

### 4. Payments of Rs 25,000 or more are 10% of transactions and 51% of fraud value
They are 14% of fraud cases. Very small payments also have a high rate (7.2% under Rs 1,000), but only 0.2% of value.

*Business meaning:* a missed Rs 50,000 fraud costs far more than a missed Rs 500 one, so decisions should weigh the amount.
*Candidate rule:* new account, credit card, Rs 25,000 or more (R2). It catches about 23% of fraud value by flagging 3% of
payments.

![Amounts](figures/sql_03_amount.png)

### 5. Credit cards have nearly three times the fraud rate of debit cards
6.5% against 2.4%. This is strongest in product C (16.5% against 7.4%) and W (4.3% against 1.6%), small in H and R, and
absent in S.

*Business meaning:* card type is useful together with product, not everywhere.
*Candidate rule:* product C on a credit card (R1). About 1 in 6 flagged payments is fraud.

### 6. The quietest hours have the highest fraud rate
Relative hours 5-10 hold 4.9% of transactions but **10.9% of fraud**, and the rate peaks at 11.0% in hour 9. The pattern
holds in all five products. Fewer genuine payments in those hours raise the rate, while the number of frauds is lower
than at busy times.

*Business meaning:* review cover is needed in quiet hours too. We cannot say what local time this is.
*Candidate rule:* hours 5-10 with the same email domain on both sides (R3).

![Hours](figures/sql_05_relative_hour.png)

### 7. Mobile and matching email domains add risk in some products
Mobile is riskier than desktop in product S (13.1% against 4.5%) and R (7.0% against 2.0%), slightly in H and C. The same
purchaser and recipient email domain goes with more fraud in H (8.6% against 3.0%) and R (4.1% against 2.3%).

*Caution:* overall, payments with identity data have 7.2% fraud against 2.1% without. This is mostly **product mix**, since
product W never has identity data. It should not be reported as a finding on its own.
*Candidate rule:* product H or R, on mobile, same email domain (R4).

### 8. Fraud is concentrated, and tends to repeat
The top 10% of customers with fraud (640) account for **57% of fraud value**. In the week after a customer's first fraud,
excluding the first 24 hours, 82% of their transactions are also fraud. Part of this comes from the labelling rule.

*Business meaning:* blocking a card quickly after a confirmed fraud protects real money, but the size of that benefit
cannot be measured cleanly from these labels.
*Candidate rule:* put a customer on a watchlist once fraud is **confirmed**, allowing for the reporting delay.

## Fraud over time

The weekly fraud rate was 2.1-2.9% in weeks 1-4 and mostly 3-4.5% afterwards. The first month was also recorded differently
(see the data quality summary), so this rise may not be a real increase in fraud.

![Fraud over time](figures/sql_01_fraud_over_time.png)

## How the candidate rules perform

Rules were picked on the train period and then checked on validation. Parts of the analysis above used both periods, so
this is a stability check. The fair test is the final test period, in the next step.

| Rule | Period | Payments flagged | Fraud among flagged | Fraud caught | Fraud value caught | Genuine flagged |
|---|---|---:|---:|---:|---:|---:|
| R1 Product C, credit card | Train | 4.7% | 16.2% | 22.7% | 7.8% | 4.1% |
| | Validation | 4.9% | 17.9% | 23.5% | 8.7% | 4.2% |
| R2 Account up to 7 days, credit, Rs 25,000+ | Train | 3.4% | 6.6% | 6.6% | 23.1% | 3.3% |
| | Validation | 2.5% | 9.0% | 6.0% | 22.7% | 2.4% |
| R3 Hours 5-10, same email domain | Train | 1.3% | 16.5% | 6.4% | 3.4% | 1.1% |
| | Validation | 1.2% | 28.6% | 8.8% | 3.3% | 0.9% |
| R4 H or R, mobile, same email domain | Train | 2.4% | 9.7% | 7.0% | 10.8% | 2.3% |
| | Validation | 1.1% | 13.9% | 3.9% | 5.9% | 0.9% |
| R5 Five or more payments in 24h (comparison only) | Train | 4.9% | 6.4% | 9.2% | 7.7% | 4.7% |
| | Validation | 3.3% | 9.3% | 8.2% | 6.3% | 3.1% |
| **Any of R1-R4** | Train | 11.2% | 11.4% | 37.8% | 39.4% | 10.3% |
| | Validation | 9.2% | 15.3% | 37.2% | 37.6% | 8.1% |

**Simple rules are not enough.** Together they catch about 37% of fraud, but interrupt 8.1% of genuine payments in
validation, four times the 2% limit we assumed. That gap is the case for a scoring model.
