"""Ask Gemini to write up the selected cases, and check every summary against its fact pack.

A summary is rejected if it contains a number, field name or action that is not in the fact pack, skips the main
reason, gives a masked field a meaning, or says the payment IS fraud. A rejected summary gets one retry with the
problems listed. If it fails again, a fixed template is used instead.

    .venv/bin/python scripts/14_ai_summaries.py
"""

import json
import re

import pandas as pd

from _common import OUTPUTS, PROCESSED, load_config
from _llm import Gemini, QuotaFinished

INSTRUCTIONS = """You write short case notes for fraud analysts at a payments company. You get a JSON list of fact packs.
Return JSON: {"cases": [{"case_id", "what_happened", "why_flagged", "reason_ids", "what_to_check", "unknown"}]}.
- what_happened: 1-2 sentences with the amount, the fraud probability and the action.
- why_flagged: 1-3 sentences based only on the listed reasons. It must cover R1.
- reason_ids: ids of the reasons you used.
- what_to_check: a list of 2-3 checks an analyst could do next.
- unknown: 1-2 sentences on what the facts do not tell us. If a reason is masked, say its meaning is not disclosed.
Rules:
- Use ONLY facts in that case's fact pack. Copy numbers exactly as given; do not calculate, round or convert them.
- Do not use any other number, not even in words (for example "three payments").
- A field marked masked has no known meaning. Never say or suggest what it measures.
- The score is a probability. Never state that the payment is fraud, is genuine, or that a card was stolen.
- Say "estimated customer", because the customer ID is a guess. Amounts are in Rs.
- Plain, neutral English. No advice to contact the police and no claims about real-time detection."""

WORD_NUMBERS = dict(zip("two three four five six seven eight nine ten eleven twelve".split(), range(2, 13)))
CLAIMS = r"confirmed fraud|is fraud\b|is fraudulent|was fraudulent|fraudulent (payment|transaction|activity)|stolen|fraudster|is genuine|is legitimate|real[- ]time"
MEANING = r"\b(measures?|represents?|indicates?|refers? to|stands? for|counts how|means that|suggests?|number of (addresses|cards|devices))\b"
INVENTED = r"\bip\b|delivery|geolocation|\bcity\b|\bcountry\b|proxy|\bvpn\b|fingerprint|phone number|number of addresses|merchant|\bbin\b"
DIRECTION = r"(higher|lower) than (\d+)"
ACTION_WORDS = {"OTP": r"\botp\b", "block": r"\bblock(ed|ing)?\b", "manual review": r"\breview(ed)?\b"}


def numbers_in(text):
    text = re.sub(r"\b([CDVMR]\d+|id_\d+|card\d|addr\d|D1_minus_D\d+)\b", " ", text)          # names, not numbers
    found = {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
    return found | {float(v) for w, v in WORD_NUMBERS.items() if re.search(rf"\b{w}\b", text.lower())}


def fields_in(text):
    return set(re.findall(r"\b(?:[CDVM]\d+|id_\d+|D1_minus_D\d+)\b", text))


def problems(answer, pack):
    """Every way this summary disagrees with its fact pack. An empty list means it passed."""
    needed = ["what_happened", "why_flagged", "reason_ids", "what_to_check", "unknown"]
    if not isinstance(answer, dict) or any(not answer.get(k) for k in needed):
        return ["a section is missing"]
    checks = answer["what_to_check"] if isinstance(answer["what_to_check"], list) else [answer["what_to_check"]]
    text = " ".join([str(answer["what_happened"]), str(answer["why_flagged"]), *map(str, checks), str(answer["unknown"])])
    facts = json.dumps(pack)
    found = []
    # numbers: the fact pack names (such as payments_last_24_hours) also contain valid periods
    allowed = numbers_in(facts.replace("_", " ")) | {numbers_in(f"{pack['amount_rs']}").pop()}
    if extra := numbers_in(text.replace(pack["case_id"], " ")) - allowed:
        found.append(f"numbers not in the fact pack: {sorted(extra)}")
    if extra := fields_in(text) - fields_in(facts):
        found.append(f"fields not in the fact pack: {sorted(extra)}")
    if extra := set(re.findall(DIRECTION, text.lower())) - set(re.findall(DIRECTION, facts)):
        found.append(f"comparisons not in the fact pack: {sorted(extra)}")
    if m := re.search(MEANING, str(answer["why_flagged"]).lower()):
        found.append(f"why_flagged may give a field a meaning: '{m.group(0)}'")
    ids = {r["id"] for r in pack["reasons"]}
    if not set(answer["reason_ids"]) <= ids or "R1" not in answer["reason_ids"]:
        found.append("reason_ids must include R1 and only listed ids")
    main = pack["reasons"][0]["reason"]
    if fields_in(main) and not fields_in(main) & fields_in(str(answer["why_flagged"])):
        found.append(f"why_flagged must name the main reason's field: {sorted(fields_in(main))}")
    happened = str(answer["what_happened"]).lower()
    if not re.search(ACTION_WORDS[pack["action"]], happened):
        found.append(f"what_happened must state the action: {pack['action']}")
    for other, pattern in ACTION_WORDS.items():
        if other not in (pack["action"], "manual review") and re.search(pattern, happened):
            found.append(f"what_happened mentions a different action: {other}")
    if not {float(pack["amount_rs"]), pack["fraud_probability_pct"]} <= numbers_in(happened):
        found.append("what_happened must give the amount and the probability")
    if m := re.search(CLAIMS, text.lower()):
        found.append(f"claims too much: '{m.group(0)}'")
    if (m := re.search(INVENTED, text.lower())) and m.group(0) not in facts.lower():
        found.append(f"mentions something not in the facts: '{m.group(0)}'")
    if any(r["masked"] for r in pack["reasons"]) and not re.search(r"not disclosed|undisclosed|masked|not known|unknown", str(answer["unknown"]).lower()):
        found.append("unknown must say that masked fields have no disclosed meaning")
    return found


def template(pack):
    """The fallback: plain, fixed wording."""
    act = {"OTP": "sent to OTP", "block": "blocked", "manual review": "sent to manual review"}[pack["action"]]
    return {
        "case_id": pack["case_id"],
        "what_happened": f"A payment of Rs {pack['amount_rs']:,} was given a fraud probability of {pack['fraud_probability_pct']}% and was {act}.",
        "why_flagged": "Main reasons: " + "; ".join(r["reason"] for r in pack["reasons"]) + ".",
        "reason_ids": [r["id"] for r in pack["reasons"]],
        "what_to_check": ["Compare the payment with the estimated customer's earlier activity.", "Confirm the payment with the cardholder."],
        "unknown": "The customer ID is estimated, and the meaning of masked fields is not disclosed.",
    }


def ask_batch(llm, packs, feedback=None):
    message = json.dumps(packs) if feedback is None else json.dumps(
        [{"fact_pack": p, "your_last_answer_was_rejected_because": f} for p, f in zip(packs, feedback)])
    answer, model = llm.ask(INSTRUCTIONS, message)
    rows = answer.get("cases", []) if isinstance(answer, dict) else answer or []
    return {r.get("case_id"): r for r in rows if isinstance(r, dict)}, model


def main():
    cases = pd.read_parquet(PROCESSED / "cases.parquet").dropna(subset=["summary_group"]).reset_index(drop=True)
    packs = [json.loads(p) for p in cases["fact_pack"]]
    size = load_config()["case_summaries"]["cases_per_request"]
    llm, rows, stopped = Gemini(), [], False
    print("models, in order:", llm.models, flush=True)
    for start in range(0, len(packs), size):
        batch = packs[start:start + size]
        try:
            answers, model = ask_batch(llm, batch)
        except QuotaFinished:
            stopped = True
            break
        first = [problems(answers.get(p["case_id"]), p) for p in batch]
        retry = [(p, f) for p, f in zip(batch, first) if f]
        second, model2 = {}, None
        if retry:
            try:
                second, model2 = ask_batch(llm, [p for p, _ in retry], [f for _, f in retry])
            except QuotaFinished:
                stopped = True
        for p, f in zip(batch, first):
            final, how, again, used = answers.get(p["case_id"]), "passed first time", [], model
            if f:
                again = problems(second.get(p["case_id"]), p)
                final, how, used = (second[p["case_id"]], "passed on retry", model2) if not again else (template(p), "template used", None)
            rows.append({"case_id": p["case_id"], "result": how, "model": used, "first_problems": "; ".join(f),
                         "retry_problems": "; ".join(again), "summary": json.dumps(final)})
        print(f"{len(rows)}/{len(packs)} done, {sum(r['result'] == 'passed first time' for r in rows)} passed first time", flush=True)
        if stopped:
            break
    done = pd.DataFrame(rows)
    done.merge(cases[["case_id", "summary_group"]], on="case_id").to_parquet(PROCESSED / "summaries.parquet", index=False)
    kinds = done["first_problems"].str.split("; ").explode().str.split(":").str[0].replace("", pd.NA).dropna().value_counts()
    report = {"cases_selected": len(packs), "cases_done": len(done), "stopped_by_quota": stopped,
              "results": done["result"].value_counts().to_dict(), "models_used": done["model"].value_counts().to_dict(),
              "first_try_problems": kinds.to_dict(),
              "retry_problems": done.loc[done.retry_problems != "", "retry_problems"].tolist()}
    (OUTPUTS / "results" / "ai_summary_checks.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
