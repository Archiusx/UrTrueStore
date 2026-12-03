"""Pure-Python NLP layer (no dependencies, works on Vercel): Hinglish phonetic normalisation + char-n-gram intent classifier.
phonetic_fix(): 'juute'->'joote', 'nile'->'neela', 'kaale'->'kala' (only when the word is NOT already known and the match is unique).
intent(): prototype-sentence TF-IDF cosine over char trigrams -> catalogue / policy / scope / greeting / None. Used only as a fallback, never to invent facts."""
import math, re
from collections import defaultdict
from . import lexicon as L
from .textutil import COLORS, tokens

def pkey(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("ou", "u"), ("ph", "f"), ("kh", "k"), ("gh", "g"), ("bh", "b"), ("dh", "d"), ("th", "t"), ("sh", "s"), ("ch", "c"), ("w", "v"), ("z", "j"), ("y", "i"), ("o", "u"), ("e", "i")):
        w = w.replace(a, b)
    w = re.sub(r"(.)\1+", r"\1", w)
    return w[0] + re.sub(r"[aeiu]", "", w[1:]) if w else w   # keep first letter, drop later vowels

_LEX = None
def _lex():
    global _LEX
    if _LEX is None:
        words = set(L.CATEGORY_WORDS) | set(L.NEEDS) | set(L.POLICY_WORDS) | L.CHEAP | L.BEST | L.PRICEY | {w for al in COLORS.values() for a in al for w in tokens(a)}
        m = defaultdict(set)
        for w in words:
            if len(w) >= 4 and w.isalpha(): m[pkey(w)].add(w)
        _LEX = ({k: v for k, v in m.items() if len(k) >= 2}, words)
    return _LEX

def phonetic_fix(tok, known=()):
    """Return the lexicon word this token is a phonetic spelling of, else the token itself."""
    if len(tok) < 4 or not tok.isalpha() or tok in known: return tok
    m, words = _lex()
    if tok in words: return tok
    c = m.get(pkey(tok))
    if not c: return tok
    def meaning(w):
        for cl, al in COLORS.items():
            if w in {x for a in al for x in tokens(a)}: return ("c", cl)
        return ("k", tuple(L.CATEGORY_WORDS[w])) if w in L.CATEGORY_WORDS else ("w", w)
    return sorted(c)[0] if len({meaning(w) for w in c}) == 1 else tok     # accept only if every phonetic candidate means the same thing

PROTO = {
    "catalogue": ["what items are available in the catalogue", "which products do you sell", "catalogue me konse items hain", "kya kya milta hai aapke yahan", "show me everything you have", "kitne products hain store mein", "list all categories"],
    "policy": ["what is the return policy", "can i return or exchange this", "shipping and delivery time", "warranty kitne din ki hai", "refund kab milega", "cancel order policy"],
    "scope": ["track my order", "where is my order", "payment failed", "apply coupon code", "login to my account", "mera order kahan hai"],
    "greeting": ["hello", "hi there", "namaste", "good morning", "thanks a lot", "bye"],
}
def _ng(t): 
    out = []
    for w in tokens(t): w = f" {w} "; out += [w[i:i + 3] for i in range(max(1, len(w) - 2))]
    return out
_IDX = None
def _build():
    global _IDX
    docs = [(k, s) for k, v in PROTO.items() for s in v]; df = defaultdict(int)
    tfs = []
    for k, s in docs:
        tf = defaultdict(int)
        for g in _ng(s): tf[g] += 1
        tfs.append((k, tf))
        for g in tf: df[g] += 1
    idf = {g: math.log(1 + len(docs) / c) for g, c in df.items()}
    vecs = []
    for k, tf in tfs:
        w = {g: (1 + math.log(c)) * idf[g] for g, c in tf.items()}; n = math.sqrt(sum(x * x for x in w.values())) or 1
        vecs.append((k, {g: x / n for g, x in w.items()}))
    _IDX = (idf, vecs)

def intent(text, thr=0.55):
    """-> (label, score) or (None, score)"""
    if _IDX is None: _build()
    idf, vecs = _IDX; tf = defaultdict(int)
    for g in _ng(text):
        if g in idf: tf[g] += 1
    if not tf: return None, 0.0
    q = {g: (1 + math.log(c)) * idf[g] for g, c in tf.items()}; n = math.sqrt(sum(x * x for x in q.values())) or 1
    best, bs = None, 0.0
    for k, v in vecs:
        s = sum(x / n * v.get(g, 0) for g, x in q.items())
        if s > bs: best, bs = k, s
    return (best if bs >= thr else None), round(bs, 3)
