"""Turn the model's SHAP values into plain-English reasons.

Similar features are added together into one family, so a case never lists the same reason twice. Fields whose meaning
Vesta does not disclose are always described as "masked"; we never guess what they stand for. Values of masked fields
are shown only as a level compared with the train period ("higher than 97% of train payments").
"""

import re

import numpy as np

# family -> (is the meaning masked?, short label)
FAMILIES = {
    "amount": (False, "Amount"), "time": (False, "Time of day or week"), "card activity": (False, "Recent card activity"),
    "customer activity": (False, "Recent customer activity"), "first seen": (False, "First time seen"),
    "product and card type": (False, "Product and card type"), "email": (False, "Email domain"),
    "device": (False, "Device"), "how common": (False, "How common the details are"), "account age": (False, "Account age"),
    "missing data": (False, "Missing data"), "card and address codes": (True, "Card and address codes"),
    "Vesta counts": (True, "Vesta count fields"), "Vesta day gaps": (True, "Vesta day-gap fields"),
    "Vesta match flags": (True, "Vesta match flags"), "Vesta identity fields": (True, "Vesta identity fields"),
    "Vesta engineered fields": (True, "Vesta engineered fields"),
}


def family_of(feature):
    if feature.startswith("amount_"): return "amount"
    if feature.startswith("relative_"): return "time"
    if feature.startswith("cust_"): return "customer activity"
    if re.match(r"card_(seconds|count|amount)", feature): return "card activity"
    if feature.startswith("first_seen"): return "first seen"
    if feature in ("ProductCD", "card4", "card6"): return "product and card type"
    if "email" in feature and not feature.startswith(("freq_", "missing_")): return "email"
    if feature in ("DeviceType", "os_family", "browser_family", "has_identity"): return "device"
    if feature.startswith("freq_"): return "how common"
    if feature == "D1": return "account age"
    if feature.startswith("missing_"): return "missing data"
    if feature in ("card2", "card3", "card5", "addr1", "addr2", "dist1", "dist2"): return "card and address codes"
    if re.match(r"C\d+$", feature): return "Vesta counts"
    if re.match(r"D\d+", feature): return "Vesta day gaps"
    if re.match(r"M\d$", feature): return "Vesta match flags"
    if re.match(r"id_\d+$", feature): return "Vesta identity fields"
    if re.match(r"V\d+$", feature): return "Vesta engineered fields"
    raise ValueError(feature)


def level(value, train_sorted):
    """Where a value sits among the train values, in words."""
    if value != value:
        return "missing"
    below = np.searchsorted(train_sorted, value, side="left") / len(train_sorted)
    above = 1 - np.searchsorted(train_sorted, value, side="right") / len(train_sorted)
    if below >= .5:
        return f"higher than {min(int(100 * below), 99)}% of train payments"
    if above >= .5:
        return f"lower than {min(int(100 * above), 99)}% of train payments"
    return "a typical value"


def sentence(family, feature, value, row, train_sorted):
    """One factual sentence about the strongest feature in the family. It states what was seen, not why."""
    missing = value is None or value != value
    lev = level(value, train_sorted) if train_sorted is not None else None
    if FAMILIES[family][0]:
        shown = lev if lev else ("missing" if missing else f"'{value}'")
        return f"{FAMILIES[family][1]} (masked): strongest is {feature}, {shown}"
    if family == "amount":
        return f"Amount Rs {row['amount_rounded']:,}, {level(row['amount_log'], row['_amount_sorted'])}"
    if family == "time":
        return f"Paid in relative hour {int(row['relative_hour'])} (not a clock time)"
    if family in ("card activity", "customer activity"):
        who = "Card code (card1)" if family == "card activity" else "Customer (estimated)"
        prefix = "card" if family == "card activity" else "cust"
        n = int(row[f"{prefix}_count_30d"])
        return f"{who} has no earlier payments in the last 30 days" if n == 0 else f"{who} has {n} earlier payments in the last 30 days, {int(row[f'{prefix}_count_24h'])} in the last 24 hours"
    if family == "first seen":
        return "First time this customer (estimated) appears in the data" if row["first_seen_customer"] == 1 else "Some of these details were not seen together before"
    if family == "product and card type":
        return f"Product {row['ProductCD']} paid with a {row['card6']} card"
    if family == "email":
        p, r = row["P_emaildomain"], row["R_emaildomain"]
        text = lambda e: "missing" if e is None or e != e else e
        return f"Purchaser email domain {text(p)}, recipient email domain {text(r)}"
    if family == "device":
        return "No device data" if row["DeviceType"] is None or row["DeviceType"] != row["DeviceType"] else f"Paid on {row['DeviceType']}"
    if family == "how common":
        name = {"freq_card1": "card code", "freq_addr1": "billing area", "freq_P_emaildomain": "purchaser email domain",
                "freq_R_emaildomain": "recipient email domain", "freq_DeviceInfo": "device model", "freq_id_33": "screen size"}[feature]
        return f"How often this {name} appeared in train: " + ("not recorded" if missing else "never" if value == 0 else lev)
    if family == "account age":
        return "Account age not known" if missing else f"Account is {int(value)} days old (D1, assumed to mean account age)"
    return "Pattern of missing fields in this payment"


def explain(shap_row, features, row, train_sorted, keep=4, most_masked=2):
    """Top families that push the score UP, with their share of all upward push.
    At most two masked families are listed, so that a reader also gets reasons they can act on."""
    total, strongest = {}, {}
    for f, s in zip(features, shap_row):
        fam = family_of(f)
        total[fam] = total.get(fam, 0) + s
        if fam not in strongest or s > strongest[fam][1]:
            strongest[fam] = (f, s)
    upward = sum(v for v in total.values() if v > 0)
    best = []
    for f in sorted((f for f in total if total[f] > 0), key=lambda f: -total[f]):
        if len(best) < keep and not (FAMILIES[f][0] and sum(FAMILIES[b][0] for b in best) == most_masked):
            best.append(f)
    return [{"id": f"R{i}", "reason": sentence(fam, strongest[fam][0], row[strongest[fam][0]], row,
                                               train_sorted.get(strongest[fam][0])),
             "masked": FAMILIES[fam][0], "share_of_upward_push_pct": round(100 * total[fam] / upward), "family": fam}
            for i, fam in enumerate(best, 1)]
