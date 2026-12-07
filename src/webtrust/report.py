"""Render a verdict for people (text, Markdown) or machines (JSON)."""
from __future__ import annotations

import json

from .makerchecker import Verdict

NOTE = ("An automated estimate, not a legal finding. A high score means the site could not be verified "
        "as a real business; it does not prove fraud.")
STATE = {"agreed": "maker and checker agree", "riskier_published": "maker and checker were one band apart; the riskier band is shown",
         "under_review": "maker and checker disagree by two or more bands; held for a person to review", "maker_only": "checker not run"}


def _pts(r) -> str:
    p = r["points"] if isinstance(r, dict) else r.points
    if p == "gate":
        return "gate"
    p = float(p)
    return f"+{p:g}" if p > 0 else f"{p:g}"


def to_json(v: Verdict, evidence: bool = False) -> str:
    return json.dumps(v.to_dict(evidence=evidence), indent=2, default=str)


def to_text(v: Verdict) -> str:
    d = v.to_dict(evidence=False)
    out = [f"WebTrust  {d['url']}", "",
           f"  {d['risk_score']}%  {d['verdict']}",
           f"  {STATE[d['state']]}"]
    if d["checker"]:
        out.append(f"  maker ({d['maker']['profile']}): {d['maker']['band']}   checker ({d['checker']['profile']}): {d['checker']['band']}")
    out.append(f"  {d['checks_run']} checks run, confidence {round(d['confidence'] * 100)}%, rules {d['rules_version']}")
    out.append("")
    if d["gates"]:
        out.append("Proof of fabrication")
        out += [f"  gate  {g.get('check', g.get('text', ''))}\n        {g.get('evidence', g.get('question', ''))}" for g in d["gates"]]
        out.append("")
    if d["red_flags"]:
        out.append("Red flags (worst per group)")
        out += [f"  {_pts(r):>5}  {r['check']}\n         {r['evidence']}" for r in d["red_flags"]]
        out.append("")
    if d["customer"] or d["combinations"]:
        out.append("From what happened to you")
        out += [f"  {_pts(e):>5}  {e['text']}" + (f"  ({e['note']})" if e.get("note") else "") for e in d["customer"] + d["combinations"]]
        out.append("")
    if d["green_flags"]:
        out.append("In its favour")
        out += [f"  {_pts(r):>5}  {r['check']}\n         {r['evidence']}" for r in d["green_flags"]]
        out.append("")
    if d["cloaking"]:
        out += [f"Cloaking: {d['cloaking']}", ""]
    for n in d["notes"]:
        out.append(f"Note: {n}")
    out.append(NOTE)
    return "\n".join(out)


def to_markdown(v: Verdict) -> str:
    d = v.to_dict(evidence=False)
    rows = lambda items: "\n".join(f"| {_pts(r)} | {r['check']} | {r['evidence'].replace('|', '/')} |" for r in items)
    md = [f"# WebTrust report: `{d['site']}`", "",
          f"**{d['risk_score']}% · {d['verdict']}** ({STATE[d['state']]}). Rules {d['rules_version']}.", ""]
    if d["gates"]:
        md += ["## Proof of fabrication", "", "| Points | Check | Evidence |", "|---|---|---|", rows([g for g in d["gates"] if "check" in g]), ""]
    if d["red_flags"]:
        md += ["## Red flags", "", "| Points | Check | Evidence |", "|---|---|---|", rows(d["red_flags"]), ""]
    if d["green_flags"]:
        md += ["## In its favour", "", "| Points | Check | Evidence |", "|---|---|---|", rows(d["green_flags"]), ""]
    md += [f"> {NOTE}"]
    return "\n".join(md)
