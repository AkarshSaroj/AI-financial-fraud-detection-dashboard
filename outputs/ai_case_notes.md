# Reasons and AI case notes

## Reasons

Each of the 4,165 flagged test payments gets up to four reasons from the model's SHAP values. The values add up to the
model's own output (largest gap 0.0000000007). Similar features are grouped, and at most two reasons come from masked fields.

**A limit:** in 86% of cases the strongest reason is a masked Vesta field. The reason is true to the model, but it does not
tell an analyst much. We say "masked" and never guess a meaning. SHAP explains the score, not the cause of a fraud.

## AI case notes

Gemini wrote notes for 100 cases, chosen by a rule fixed beforehand in `config/assumptions.yaml`:

- **40 high value:** the most money at risk
- **30 borderline:** OTP cases where the check was only just worth it
- **30 false alarms:** genuine payments the model scored highest. The true outcome picks the case but is never sent to the AI.

Gemini got a small fact sheet per case (score, rounded amount, action, reasons, earlier activity). It got no raw Vesta rows,
transaction IDs or labels.

### Automatic checks

Code compares each note with its fact sheet: numbers, field names, higher/lower comparisons, the action, the main reason,
and any claim that a payment "is fraud". A failed note gets one retry, then a fixed template.

| Result | Notes |
|---|---:|
| Passed first time | 97 |
| Passed on the retry | 3 |
| Template used | 0 |

**The checks were tightened once, after the notes were written.** The first version passed all 100. To test it, wrong details
were put into good notes on purpose. It caught changed amounts, wrong actions, invented fields and fraud claims every time, but
missed swapped "higher/lower" and invented meanings. After fixing that, it caught 96 of 97 swaps and all 100 copies of one
invented meaning. All notes were checked again: 3 failed for suggesting checks on IP or delivery data that is not in the facts.

These checks use word lists, so a differently worded invented meaning could still get through.

### Manual check

An AI assistant (Claude) read 21 notes against their fact sheets (7 per group, random). No human has
reviewed them yet.

- Numbers, reasons and actions: all correct. No masked field was given a meaning.
- One of the 21 suggested checking IP data and one delivery data. Both were among the 3 rewritten notes.
- Many notes repeat the facts closely, and the suggested checks are general. A few use labels such as "R1", which an analyst
  would not know.

It then read 10 more (random, spread over the three groups):

- Numbers and actions: all correct. No masked field was given a meaning.
- 5 of the 10 left out a stronger reason and gave a weaker one instead. The checks do not catch this.
- 1 said the customer's history was unknown, although the facts show no payments in the last 30 days.

**Not measured:** whether the notes save analysts time or improve decisions.
