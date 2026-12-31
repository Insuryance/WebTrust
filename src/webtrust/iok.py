"""A native matcher for IOK (Indicator of Kit) rules by phish.report.

IOK rules are Sigma-style YAML describing phishing kits by what appears in a page's title,
HTML, DOM, JavaScript, CSS, cookies, headers and requested URLs. The ruleset is vendored in
data/iok/ under its ODbL-1.0 licence (credit: https://phish.report/IOK).

Without a browser, `dom` falls back to the server HTML and `requests` to every URL the HTML
references; run with --browser to give the rules the real DOM and network log.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional
from urllib.parse import urljoin

import yaml
from bs4 import BeautifulSoup

from .domains import data_file


@dataclass
class Rule:
    id: str
    title: str
    detection: dict
    condition: str
    tags: List[str]
    references: List[str]


FINGERPRINT_TAGS = ("kit", "target", "crypto_drainer", "exfiltration", "malware", "threat_actor", "cryptocurrency")


def is_fingerprint(rule: "Rule") -> bool:
    """True for rules that identify a specific kit, target, drainer or exfiltration channel."""
    return any(t.split(".")[0] in FINGERPRINT_TAGS for t in rule.tags)


def is_exfiltration(rule: "Rule") -> bool:
    return any(t.split(".")[0] == "exfiltration" for t in rule.tags)


@lru_cache(maxsize=1)
def rules() -> List[Rule]:
    out = []
    folder = data_file("iok")
    for entry in sorted(folder.iterdir(), key=lambda e: e.name):
        if not entry.name.endswith((".yml", ".yaml")):
            continue
        try:
            doc = yaml.safe_load(entry.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            continue
        if not isinstance(doc, dict) or "detection" not in doc:
            continue
        det = dict(doc["detection"])
        cond = det.pop("condition", None)
        if not cond:
            continue
        out.append(Rule(entry.name.rsplit(".", 1)[0], doc.get("title", entry.name), det,
                        cond if isinstance(cond, str) else " or ".join(cond), doc.get("tags") or [], doc.get("references") or []))
    return out


def page_fields(html: str, base_url: str, scripts: Dict[str, str], headers: Dict[str, str],
                dom: Optional[str] = None, requests: Optional[List[str]] = None, hostname: str = "") -> Dict[str, object]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    js = [s.string for s in soup.find_all("script") if s.string] + list(scripts.values())
    css = [s.string for s in soup.find_all("style") if s.string]
    reqs = requests if requests is not None else sorted({urljoin(base_url, t.get(a)) for t in soup.find_all(["script", "link", "img", "iframe", "source", "form", "embed"])
                                                      for a in ("src", "href", "action") if t.get(a)})
    cookies = [c.split(";", 1)[0].strip() for c in headers.get("set-cookie", "").split(",") if "=" in c]
    return {"title": [title], "hostname": hostname, "html": html, "dom": dom or html, "js": js, "css": css,
            "cookies": cookies, "headers": [f"{k}: {v}" for k, v in headers.items()], "requests": reqs}


def _match_one(field_vals, op: str, needle: str) -> bool:
    n = str(needle).casefold()
    for v in field_vals:
        s = str(v).casefold() if op != "re" else str(v)
        if op == "contains" and n in s:
            return True
        if op == "startswith" and s.startswith(n):
            return True
        if op == "endswith" and s.endswith(n):
            return True
        if op == "equals" and s == n:
            return True
        if op == "re":
            try:
                if re.search(str(needle), s):
                    return True
            except re.error:
                return False
    return False


def _selection(sel, fields) -> bool:
    if isinstance(sel, list):  # list of maps = OR
        return any(_selection(s, fields) for s in sel if isinstance(s, dict))
    if not isinstance(sel, dict):
        return False
    for key, val in sel.items():
        parts = key.split("|")
        name, mods = parts[0], parts[1:]
        op = next((m for m in mods if m in ("contains", "startswith", "endswith", "re")), "equals")
        want_all = "all" in mods
        fv = fields.get(name)
        if fv is None:
            return False
        fv = fv if isinstance(fv, list) else [fv]
        needles = val if isinstance(val, list) else [val]
        results = [_match_one(fv, op, nd) for nd in needles]
        if not (all(results) if want_all else any(results)):
            return False
    return True


def _eval(cond: str, det: dict, fields) -> bool:
    cache: Dict[str, bool] = {}

    def sel(name: str) -> bool:
        if name not in cache:
            cache[name] = _selection(det.get(name), fields) if name in det else False
        return cache[name]

    tokens = re.findall(r"\(|\)|\band\b|\bor\b|\bnot\b|\b(?:all|1|any)\s+of\s+[\w*]+|[\w*]+", cond)
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def take():
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def atom():
        t = take()
        if t == "(":
            v = expr()
            if peek() == ")":
                take()
            return v
        if t == "not":
            return not atom()
        m = re.match(r"(all|1|any)\s+of\s+([\w*]+)", t)
        if m:
            q, pat = m.groups()
            names = list(det) if pat == "them" else [k for k in det if re.fullmatch(pat.replace("*", ".*"), k)]
            vals = [sel(n) for n in names]
            return bool(vals) and (all(vals) if q == "all" else any(vals))
        return sel(t)

    def term():
        v = atom()
        while peek() == "and":
            take()
            v = atom() and v
        return v

    def expr():
        v = term()
        while peek() == "or":
            take()
            v = term() or v
        return v

    try:
        return expr()
    except IndexError:
        return False


def match(fields: Dict[str, object]) -> List[Rule]:
    return [r for r in rules() if _eval(r.condition, r.detection, fields)]
