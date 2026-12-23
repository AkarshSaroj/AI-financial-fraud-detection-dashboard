# Model results

Real card transactions from Vesta (IEEE-CIS), framed for the fictional company "Zuvopay".
Final test: **85,430 payments over 30 days (days 153-182), 2,994 fraud (3.50%)**.

**The final test was scored once.** Features, settings, calibration and cut-offs were committed first (`4d102c2`), the
script checks that nothing changed since, and nothing was tuned afterwards.

## Did it meet the targets we set beforehand?

| Target | Result | Met? |
|---|---|---|
| PR-AUC at least 2x the rules | 0.527 vs 0.114: **4.6x** (95% interval 4.2-5.2x) | Yes |
| More fraud value caught than rules, same number of alerts | **13.0%** vs 5.2% | Yes |
| At most 2% of genuine payments interrupted | **2.28%** | **No** |
| Total cost at least 25% below rules | **42% lower** (35-47%), simulated | Yes |

The interruption miss is explained in [decision_policy.md](decision_policy.md).

## All methods on the same test

"1% review" means the 1% of payments with the highest scores each day (about 28 a day).

| Method | PR-AUC | ROC-AUC | Precision, 1% review | Fraud caught, 1% review | Fraud value caught, 1% review | Fraud caught at 2% genuine interruption |
|---|---:|---:|---:|---:|---:|---:|
| **LightGBM model** | **0.527** (0.497-0.557) | **0.904** | **82%** | **23.1%** | **13.0%** | **51.7%** |
| Logistic regression | 0.445 (0.411-0.482) | 0.865 | 78% | 21.8% | 10.7% | 43.5% |
| Rules score | 0.114 (0.099-0.129) | 0.733 | 25% | 7.0% | 5.2% | 16.6% |
| Old v1 method (Isolation Forest, amount only) | 0.049 (0.044-0.055) | 0.599 | 4% | 1.2% | 11.1% | 4.0% |
| Isolation Forest, many features | 0.039 (0.034-0.049) | 0.568 | 5% | 1.5% | 1.9% | 0.8% |

Brackets are 95% intervals from 500 bootstrap samples of whole customers. A random ranking would have a PR-AUC of 0.035.

![PR-AUC](figures/model_01_pr_auc.png)

- **The old method barely beats guessing.** Only 4% of its alerts are fraud. It catches 11% of fraud value simply because
  it flags the largest payments.
- **Logistic regression is a strong, simple alternative.** The model is better, but most of the gain over rules comes from
  having good features and labels, not from LightGBM itself.
- **Ranking by money at risk works better for value.** Ranking by probability x amount instead of probability, the same
  1% catches **35%** of fraud value (rules 17%). That is why the decision policy uses rupees.

## Where the model is strong and weak

| Group | Payments | Fraud rate | PR-AUC | Fraud caught at 2% interruption |
|---|---:|---:|---:|---:|
| Customer seen in train | 25,208 | 1.6% | 0.531 (0.402-0.660) | 39% |
| **Customer not seen in train** | 60,222 | 4.3% | **0.537** (0.505-0.569) | **54%** |
| **No earlier fraud on this customer** | 82,290 | 1.5% | **0.509** (0.476-0.545) | **61%** |
| After an earlier fraud on this customer | 3,140 | 56.4% | 0.848 (0.811-0.881) | 45% |

PR-AUC depends on the fraud rate, so compare it with each group's own rate, not straight across.

- **The model does not depend on remembering customers.** It works on customers it has never seen, who account for 87% of
  test fraud.
- **It finds first frauds, not only repeats.** Vesta also labels later linked payments as fraud, which could make the result
  look better than it is. For customers with no earlier fraud, PR-AUC is still 34 times that group's fraud rate.
- 59% of test fraud (1,772 of 2,994) follows an earlier fraud on the same customer, so the headline does include many linked
  labels.

## Are the probabilities right?

Mostly. The model expected 3,195 frauds and there were 2,994 (7% too many). Predictions are close up to 0.2 and too high
above that, most of all around 0.7 (0.70 predicted, 0.56 actual). Brier score is 0.0226, against 0.0338 for always predicting the average.

![Calibration](figures/model_02_calibration.png)

## How it was built

- **Features:** 277 candidates, 230 kept. 47 were dropped because their signal did not last from early to late train. All use
  only the payment and strictly earlier payments. Labels and the customer ID are never features. See
  [feature_dictionary.md](feature_dictionary.md).
- **Settings:** five options compared on three time-ordered folds inside train. No class weights, which would distort the
  probabilities. Validation decided the number of trees (696) and the calibration, so validation scores are slightly generous.
- **D columns:** compared with account age rather than turned into dates. A fixed start date would act as a hidden customer
  ID that does not repeat in later months.

**What each feature group adds** (average PR-AUC on the train folds, 0.597 with everything):

| Change | PR-AUC change |
|---|---:|
| Only amount, time, product, card and email | -0.350 |
| Without Vesta's C counts | -0.057 |
| Without frequency features | -0.011 |
| Without match flags | -0.010 |
| Without D gaps | -0.009 |
| Without identity | -0.006 |
| Without V columns | -0.002 |
| Without missing-value features | -0.002 |
| Without our customer history, card history and first-seen features | +0.003 |
| Without the first 30 days of data | -0.021 |

- **Our own history features added nothing measurable.** Vesta's C counts already seem to hold that information. They were
  kept because the difference is within noise, but a simpler model without them would likely do as well.
- **The first 30 days help,** although they were recorded differently.
- Results vary by period: the three folds scored 0.63, 0.62 and 0.54, validation 0.60 and the final test 0.53. Expect a
  live score to move in that range.

## Leakage checks

- History features were recomputed by hand for one 123-payment customer: no mismatches.
- No single feature dominates (the largest has 3.6% of importance).
- Unseen customers score as well as seen ones.
- Not possible to check: whether Vesta's own C, D and V fields were fully known at payment time. The model depends heavily on C.

## Limits

- Real fraud labels take up to 120 days. Here train labels are used 14 days later, so a live model would be a little staler.
- The customer ID is an estimate, and it defines the "seen" and "earlier fraud" groups.
- One 30-day test period from one company's data, with an undisclosed start date. It says nothing about Indian payments.
- An early check showed overall 30-day fraud rates for the whole labelled file, including the test days. No modelling
  choice used them.
