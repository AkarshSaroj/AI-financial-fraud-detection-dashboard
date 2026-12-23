# Decision policy: approve, OTP, block or review

The model gives a fraud probability. This step turns it into an action, using costs in rupees.

> **These are simulated results on past data, with placeholder costs.** They are not savings that anyone achieved. All
> costs are in `config/assumptions.yaml`, and none is sourced.

## How a decision is made

Every payment gets **exactly one** action:

| Action | If it is fraud | If it is genuine |
|---|---|---|
| Approve | Lose the amount + Rs 1,500 dispute fee | No cost |
| OTP | 85% stopped, 15% lost as above | 5% give up: lose 10% margin + Rs 200 goodwill |
| Block | No loss | Lose 10% margin + Rs 200 goodwill |
| Manual review (Rs 60 each) | 80% caught, 20% lost as above | 2% wrongly declined, same cost as a block |

1. Work out the expected cost of approve, OTP and block from the calibrated probability and the amount.
2. Interrupt a payment only if the expected saving is at least **Rs 3,009 per genuine customer disturbed**. This
   cut-off was set on validation, to keep interruption under the cap.
3. Use the cheaper of OTP and block for those payments.
4. Send up to 1% of each day's payments to analysts, where review saves the most money. Review **replaces** the first
   action, so its benefit is not counted on top of OTP or block.

**"Interrupted"** covers OTP **and** block, plus genuine payments an analyst wrongly declines. A review itself is not
counted, because we assume it happens in the background before the money moves. The review accuracy figures (80% and 2%) are
extra placeholders added in this step.

## Results on the final test period (30 days)

| Policy | Simulated cost, Rs lakh | Saving vs approving everything | Genuine payments interrupted |
|---|---:|---:|---:|
| **Model, cost-based (recommended)** | **197.8** (176-224) | **57%** | 2.28% |
| Logistic regression, cost-based | 246.5 (222-271) | 46% | 1.98% |
| Model, one fixed cut-off | 259.4 (224-299) | 43% | 2.33% |
| Rules, cost-based | 340.0 (305-377) | 26% | 2.20% |
| Rules, one fixed cut-off | 412.5 (360-469) | 10% | 1.50% |
| Approve everything | 456.6 (403-514) | 0% | 0% |

![Cost by policy](figures/policy_01_cost.png)

- Against approving everything, the recommended policy is **Rs 2.59 crore cheaper** over the 30 days (52-61% lower).
- Against the stronger rules version, it is **Rs 1.42 crore cheaper**, or 42% (35-47%). That is the comparison used for the
  25% target.
- Costs matter as well as the model: with the same model, using costs instead of one cut-off saves another Rs 62 lakh.

**What it did:** of 85,430 payments, 95.1% were approved, 1,710 went to OTP (typically around Rs 40,000), 1,617 were blocked
(72% were fraud) and 838 were reviewed. 33% of fraud value was still approved.

## The interruption target was missed

Genuine interruption was **2.28%, above the 2% cap**. The cut-off was aimed at 1.8% on validation to leave room, and
that was not enough. The fixed cut-off and the cost-based rules went over as well. Logistic regression (1.98%) and the simple rules
stayed under. The recommended policy was above 2% in every week of the test, counting weeks from day 153. (The monitoring chart counts from day 103, so its week 10 sits just under 2%.)

The rules policy it is compared with interrupted a similar share (2.20%), so the cost advantage does not come from
interrupting more people.

**Would resetting the cut-off every week have fixed it? Not fully.** This what-if was designed *after* seeing the miss, so
it does not replace the headline. One design was fixed in advance and run once: before each week, the cut-off is set again
using only the scores of the previous 28 days, with no fraud labels.

| | Genuine payments interrupted | Simulated cost, Rs lakh |
|---|---:|---:|
| Fixed cut-off (headline) | 2.28% | 197.8 |
| Reset weekly (what-if) | 2.16% | 199.4 |

It helped a little and cost Rs 1.6 lakh more, but only one of the five test weeks came in under 2%. A likely reason is that
the model is too confident at high probabilities, so estimates made from scores alone count too few genuine customers. A
live version would also need a wider safety margin, and recalibration as fraud reports arrive. Neither has been tested.

## What if our assumptions are wrong?

Cut-offs were set again on validation for each change, then costs were read on the test period.

| Assumption | Range tried | Recommended policy, Rs lakh | Saving vs rules, cost-based |
|---|---|---|---|
| Fraud stopped by OTP | 60% to 95% | 220 to 181 | 39-45% |
| Genuine customers giving up at OTP | 2% to 15% | 195 to 204 | 42-43% |
| Dispute fee | Rs 500 to Rs 3,000 | 182 to 220 | 42% |
| Margin lost on refused payments | 5% to 20% | 191 to 207 | 41-43% |
| Review capacity | 0.5% to 3% | 206 to 173 | 41-44% |
| Fraud caught by analysts | 60% to 95% | 203 to 191 | 41-43% |

**The recommended policy was the cheapest in all 21 cases.** What changes is the action it prefers:

- **OTP effectiveness matters most.** At 85% or more, it uses OTP slightly more than block. At 70% or less, it blocks about
  twice as often or more. If real OTP performance is weak, more genuine customers are refused outright.
- **A higher margin shifts it from block to OTP,** because refusing a genuine customer costs more.
- **More review capacity always helped** in the range tried. Going from 1% to 3% cut cost by a further 12%, if analysts really
  catch 80% of fraud.
- OTP abandonment and the dispute fee change the total cost, but not the choice.

## Limits

- Costs, OTP performance and analyst accuracy are assumptions. A small live test would be needed to replace them.
- Fraudsters may change behaviour when blocked. Past data cannot show this.
- The daily review queue is picked with the whole day in view. A live queue would do slightly worse.
- Some fraud labels are linked to earlier fraud, so part of the saving comes from repeat fraud that a quick card block might
  also stop.
