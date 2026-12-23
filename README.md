# AI Fraud Detection: approve, OTP, block or review

A fraud model and decision policy built on **590,540 real card payments**. On a later month the model had never seen, it
ranked fraud **4.6 times better than rules** and cut simulated fraud cost by **42%**. It also **missed one of its four
targets**: it interrupted 2.28% of genuine customers, against a limit of 2%.

*The company, Zuvopay, is fictional. The payments are real: Vesta e-commerce data from the
[IEEE-CIS Kaggle competition](https://www.kaggle.com/competitions/ieee-fraud-detection). Costs are placeholder
assumptions, so every rupee figure is simulated.*

**Live Tableau dashboards:** [Fraud overview](https://public.tableau.com/app/profile/akarsh.saroj/viz/Zuvopay_fraud_dashboards/Fraudoverview) ·
[Model and policy performance](https://public.tableau.com/app/profile/akarsh.saroj/viz/Zuvopay_fraud_dashboards/Modelandpolicyperformance) ·
[Review operations](https://public.tableau.com/app/profile/akarsh.saroj/viz/Zuvopay_fraud_dashboards/Reviewoperations)

**Start here:** [deck](docs/Zuvopay_fraud_deck.pptx) ·
[Tableau workbook](outputs/tableau/Zuvopay_fraud_dashboards.twbx) ·
[model results](outputs/model_results.md) · [decision policy](outputs/decision_policy.md) ·
[SQL insights](outputs/sql_insights.md)

## The problem

Missing a fraud costs the full amount and a dispute fee. Stopping a good customer costs a sale and some goodwill. The
review team can check only about 1% of payments. So the question is not just "is this fraud?" but **"what should we do with
this payment?"**

## Results

Final test: 85,430 payments over 30 days, scored once, after everything was fixed.

| Target, set before the test | Result | Met? |
|---|---|---|
| Rank fraud at least 2x better than rules (PR-AUC) | 0.527 vs 0.114: **4.6x** | Yes |
| Catch more fraud value than rules with the same number of alerts | 13.0% vs 5.2% | Yes |
| Interrupt at most 2% of genuine payments | **2.28%** | **No** |
| Cost at least 25% less than rules (simulated) | **42% less** (Rs 1.98 crore vs Rs 3.40 crore) | Yes |

- **82% of the riskiest 1%** of payments were fraud, against 25% for rules.
- **It works on new customers** (PR-AUC 0.537) and on a customer's first fraud (0.509), not only on repeats.
- **Simple models do well too.** Logistic regression reached 0.445. The customer-history features I built added almost nothing.
- **About the missed 2% limit:** the cut-off gave 1.80% on the validation period, then 2.28% on the test. I have not
  proven why. Score drift stayed very low, so a drift alarm would not have caught it. Resetting the cut-off weekly, a test designed after the miss, only got it to 2.16%.

![Simulated cost by policy](outputs/figures/policy_01_cost.png)

## The app

A Streamlit app for the review team. It is a batch simulation on past data, not a live system. The review queue below shows
made-up demo payments, so that no real rows are published.

| Overview | Review queue |
|---|---|
| ![Overview](outputs/figures/app_overview.png) | ![Review queue](outputs/figures/app_queue.png) |
| **Policy simulator** | **Monitoring** |
| ![Policy simulator](outputs/figures/app_simulator.png) | ![Monitoring](outputs/figures/app_monitoring.png) |

## How it works

1. **Data checks and SQL analysis** in DuckDB. There is no customer ID, so one is estimated from card code, billing area and
   account start day.
2. **Features** use only the payment and earlier payments. 230 of 277 were kept because their signal lasted over time.
3. **Models:** rules, the first version of this project, Isolation Forest, logistic regression and LightGBM. Split by time,
   with two-week gaps: train on days 1-102, validation on 117-138, test on 153-182.
4. **Policy:** each payment gets the action with the lowest expected cost: approve, OTP, block or manual review.
5. **Reasons:** SHAP values become plain-English reasons. They add up exactly to the model's score. Fields that Vesta
   masked are described as masked, never given a made-up meaning.
6. **AI case notes:** Gemini writes a short note from a small fact sheet. Code checks every number, field and action against
   the facts. Of 100 test notes, 97 passed first time and 3 on a retry
   ([details](outputs/ai_case_notes.md)).
7. **Monitoring:** weekly drift, alert rate and interruption rate.

## Limits

- **Costs are placeholders** (`config/assumptions.yaml`). The policy stayed cheapest in all 21 cost cases tried, but the
  rupee amounts would change.
- **Labels are partly linked.** Vesta marks later payments linked to a fraud as fraud too. 59% of test fraud follows an
  earlier fraud on the same customer, so results for first frauds are shown separately.
- **Not Indian payment data.** Amounts are US-dollar e-commerce payments converted at Rs 90.
- **The model is too confident above a 20% score**, and fraud reports can take up to 120 days to arrive.
- **Not measured:** analyst time saved, speed in production, and fairness between customer groups.

## Run it

**Just the app, without the data.** The Overview and Monitoring pages show the real aggregated results. The queue and
simulator use made-up payments.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/streamlit_app.py
```

**Everything.** Raw data is not included in this repo. Get it from Kaggle: accept the rules on the
[competition page](https://www.kaggle.com/competitions/ieee-fraud-detection/data), unzip the CSVs into `data/raw/`, then run the
numbered scripts in order. On a Mac without libomp, run `sh scripts/fix_lightgbm_libomp.sh` first. Step 07 takes over an hour. Step 14
needs a free `GEMINI_API_KEY` in a `.env` file.

| Scripts | What they do |
|---|---|
| `check_data`, `01`-`04` | Check the raw data, build the database, run the SQL and draw charts |
| `05`-`07` | Build features, fit the baselines, train and calibrate LightGBM |
| `08`-`12` | Set the policy, run the final test, try other costs, write the results |
| `13`-`14` | Reasons for each flag, and AI case notes with checks |
| `15`-`16` | Weekly monitoring, and a browser check of the app |
| `17`-`19` | Tableau tables, Tableau workbook and deck |

**Tools:** Python, DuckDB, SQL, LightGBM, scikit-learn, SHAP values, Gemini, Streamlit, Tableau, PowerPoint

**Author:** [Akarsh Saroj](https://www.linkedin.com/in/akarshsaroj)
