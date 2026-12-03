"""Auditor: pure Python, 0 tokens. Every citation must exist; every number/price in the reply must come from the cited rows,
cited policy sections, or the user's own query. Failing replies are replaced, never shipped."""
import re
from difflib import SequenceMatcher
from .adapter import citation_regexes
from .textutil import tokens

NUM = re.compile(r"\d[\d,]*\.?\d*")
def _nums(text): return {n.replace(",", "").rstrip(".") for n in NUM.findall(text)}
def _id_digits(i): return _nums(i)

def audit(reply, by_id, sec_by_id, allow=()):
    rp, rs = citation_regexes(); problems = []
    pids = [m.group("id") for m in rp.finditer(reply) if m.group("id") in by_id]
    sids = [m.group("id") for m in rs.finditer(reply) if m.group("id") in sec_by_id]
    for m in rs.finditer(reply):
        if m.group("id") not in sec_by_id: problems.append(f"unknown policy section {m.group('id')}")
    for m in rp.finditer(reply):
        i = m.group("id")
        if i not in by_id and not i.startswith("POL:"): problems.append(f"unknown product id {i}")
    allowed = {str(a).replace(",", "") for a in allow} | {"0", "1", "5"}
    for i in pids:
        p = by_id[i]
        allowed |= _nums(f"{p['title']} {p['description']} {p['attr_text']} {i} {p['price']:g} {p['category']}")
        if p["rating"] is not None: allowed.add(f"{p['rating']:g}")
        if p["rating_count"] is not None: allowed.add(str(p["rating_count"]))
    for s in sids: allowed |= _nums(sec_by_id[s]["text"] + " " + sec_by_id[s]["title"])
    body = rp.sub(" ", rs.sub(" ", reply))
    for n in _nums(body):
        if n not in allowed and n.rstrip("0").rstrip(".") not in allowed: problems.append(f"unsupported number {n}")
    # every quoted price must belong to a cited product (or the user's own budget)
    for m in re.finditer(r"₹\s*(\d[\d,]*\.?\d*)", body):
        v = m.group(1).replace(",", "").rstrip(".")
        ok = any(abs(by_id[i]["price"] - float(v)) < 0.01 for i in pids) or v in {str(a) for a in allow} \
            or any(v in _nums(sec_by_id[x]["text"]) for x in sids)
        if not ok: problems.append(f"price {v} not from a cited row")
    return (not problems), problems

def note_ok(bullet, description):
    """Optional LLM note must be extractive: same numbers, same negation, high overlap with the description."""
    b, d = bullet.lower(), description.lower()
    if not _nums(b) <= _nums(d): return False
    neg = re.compile(r"\b(not|no|without|nahi|never)\b")
    if bool(neg.search(b)) != bool(neg.search(d)): return False
    bt = tokens(b)
    if not bt: return False
    dt = set(tokens(d))
    return sum(t in dt for t in bt) / len(bt) >= 0.8 and SequenceMatcher(None, b, d).find_longest_match(0, len(b), 0, len(d)).size >= min(len(b), 12)
