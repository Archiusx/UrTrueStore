import re
from .textutil import tokens, stem, STOP
from .lexicon import POLICY_WORDS

def policy_query_terms(toks):
    terms = set()
    for t in toks:
        if t in POLICY_WORDS: terms.add(POLICY_WORDS[t]); terms.add(stem(t))
        elif t not in STOP: terms.add(stem(t))
    return terms

def search_policy(sections, toks, min_score=1.0):
    """Whole sections, scored by heading/body overlap. Returns [(section, score)] best first, or []."""
    terms = policy_query_terms(toks); res = []
    for s in sections:
        head = {stem(t) for t in tokens(s["title"])} | {s["id"].split("-")[0]}
        body = {stem(t) for t in tokens(s["text"])}
        sc = 3.0 * len(terms & head) + 1.0 * len(terms & body - head)
        if sc >= min_score and (terms & (head | body)): res.append((s, sc))
    return sorted(res, key=lambda x: -x[1])
