"""Customer insights: how the link reached the person, and what they're being asked to do.

Answers are a dict {question_id: answer_index or [indexes]}. They add points (or gates) to the
website score; the same fact seen from both sides counts once, and a few combinations amplify.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Dict, List, Union

from .checks.base import Result
from .domains import data_file

Answers = Dict[str, Union[int, List[int]]]

# Customer answers that describe the same fact as a website check: count whichever is stronger, once.
SAME_FACT = {"p2p": ["U-B06"], "irrev": ["U-B06"], "pressure": ["U-C05"], "promise": ["INV-05", "LEND-02", "U-C17", "SHOP-01"]}


@lru_cache(maxsize=1)
def questions() -> List[dict]:
    return json.loads(data_file("questions.json").read_text(encoding="utf-8"))["questions"]


def validate(answers: Answers) -> Answers:
    qs = {q["id"]: q for q in questions()}
    clean: Answers = {}
    for qid, v in (answers or {}).items():
        q = qs.get(qid)
        if q is None:
            continue
        idx = v if isinstance(v, list) else [v]
        idx = [int(i) for i in idx if isinstance(i, (int, str)) and str(i).lstrip("-").isdigit() and 0 <= int(i) < len(q["answers"])]
        if idx:
            clean[qid] = idx if q.get("multi") else idx[0]
    return clean


def contributions(answers: Answers, website: List[Result]) -> List[dict]:
    """Customer-side points plus combination effects, as score() 'extra' entries."""
    answers = validate(answers)
    qs = {q["id"]: q for q in questions()}
    fired = {r.id: r for r in website if r.triggered}
    keys, out = set(), []
    for qid, v in answers.items():
        q = qs[qid]
        for i in (v if isinstance(v, list) else [v]):
            a = q["answers"][i]
            if a.get("key"):
                keys.add(a["key"])
            p = a["points"]
            if p == "n/a" or p == 0:
                continue
            twin = next((fired[w] for w in SAME_FACT.get(a.get("same_fact", ""), []) if w in fired), None)
            if twin is not None and (twin.is_gate or p != "gate" and twin.value >= p):
                out.append({"source": "customer", "id": qid, "question": q["question"], "text": a["text"], "points": 0,
                            "gate": False, "note": f"same fact as {twin.id}, counted once"})
                continue
            out.append({"source": "customer", "id": qid, "question": q["question"], "text": a["text"],
                        "points": 0 if p == "gate" else float(p), "gate": p == "gate"})
    newdom = "U-D01" in fired and fired["U-D01"].value == 2
    verified = any(r in fired and fired[r].value < 0 for r in ("U-I14", "U-T03"))
    if "pushed" in keys and "fee" in keys:
        out.append({"source": "combination", "id": "pushed+fee", "text": "They contacted you first and want money upfront: the advance-fee pattern", "points": 2.0, "gate": False})
    if "pushed" in keys and newdom:
        out.append({"source": "combination", "id": "pushed+newdom", "text": "A brand-new website was pushed to you by message", "points": 2.0, "gate": False})
    if "known" in keys and newdom:
        out.append({"source": "combination", "id": "known+newdom", "text": "Says it's a company you already use, but the website is brand new: a look-alike", "points": 2.0, "gate": False})
    if "referral" in keys and verified:
        out.append({"source": "combination", "id": "referral+verified", "text": "Personal referral plus a business the certificate or allowlist confirms", "points": -2.0, "gate": False})
    return out
