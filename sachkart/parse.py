"""Rules-first query understanding. Hard filters (budget, colour, size, material, stock, category) vs soft needs (rank only)."""
import re
from difflib import get_close_matches
from .textutil import norm, tokens, stem, STOP, canon_color, COLOR_WORDS, COLORS
from . import lexicon as L
from . import nlp

CLEAR = "__CLEAR__"
PRICE_PAT = [
    r"(?:under|below|upto|up to|within|max(?:imum)?|budget(?: is| of)?|less than|not more than|<=?)\s*(?:rs\s*)?(\d+(?:\.\d+)?)\s*(k)?\b(?!\s*(?:days?|din|hours?|weeks?|months?|years?|saal|mahine|star|stars))",
    r"(?:rs\s*)?(\d+(?:\.\d+)?)\s*(k)?\s*(?:tak|ke andar|ke ander|se kam|ke neeche|ke niche|or less|max)\b",
    r"\brs\s*(\d+(?:\.\d+)?)\s*(k)?\b",
    r"\b(\d+(?:\.\d+)?)\s*(k)?\s*(?:rs|rupees|rupee|rupaye)\b",
    r"\b(\d+(?:\.\d+)?)\s*(k)\b",
]
MIN_PAT = r"(?:above|over|more than|at least|minimum|min|>=?)\s*(?:rs\s*)?(\d+(?:\.\d+)?)\s*(k)?\b"

def _num(v, k): return float(v) * (1000 if k else 1)

RANGE_PAT = r"(?:between\s+)?(?:rs\s*)?(\d+(?:\.\d+)?)\s*(k)?\s*(?:rs\s*)?(?:-|–|—|to|se|and|aur)\s*(?:rs\s*)?(\d+(?:\.\d+)?)\s*(k)?\b"

def parse_price(q):
    mx = mn = None
    r = re.search(RANGE_PAT, q)       # "300-400", "300 to 400", "1k se 2k tak", "between 500 and 800": both ends must look like prices (>= 50)
    if r:
        a, ak, b, bk = r.groups(); lo, hi = _num(a, ak), _num(b, bk)
        if lo >= 50 and hi >= 50 and lo < hi: return hi, lo
    m = re.search(MIN_PAT, q)
    if m: mn = _num(*m.groups())
    for n, pat in enumerate(PRICE_PAT):
        m = re.search(pat, q)
        if m:
            v = _num(*m.groups())
            if v >= (1 if n == 0 else 50): mx = v; break     # explicit "under N" accepts any N (so "under 10" is honest, not ignored)
    return mx, mn

def parse_size(q):
    m = re.search(r"\b(?:size|uk|ind|sz)\s*[:\-]?\s*(xxxl|xxl|xl|xs|xxs|s|m|l|\d{1,2}(?:\.5)?)\b", q) or \
        re.search(r"\b(\d{1,2})\s*(?:number|no\.?)\b", q)
    if m: return m.group(1)
    if re.search(r"\bfree size\b", q): return "free"
    return None

def known(tok, vocab, desc_vocab=()):
    s = stem(tok)
    if s in vocab: return True
    if tok in L.ABSENT_HINTS or len(tok) < 4: return False          # curated absent list wins over fuzzy
    if s in desc_vocab: return True                                  # e.g. "sole": appears in descriptions, ranks by BM25
    m = get_close_matches(s, [v for v in vocab if v[:1] == s[:1] and abs(len(v) - len(s)) <= 2], n=1, cutoff=0.86)
    return bool(m)

def detect_categories(idx, qstems):
    head_hit, full_hit = [], []
    for c, st in idx.cats.items():
        if not st: continue
        if st[-1] in qstems:
            head_hit.append(c)
            if all(x in qstems for x in st): full_hit.append(c)
    return full_hit or head_hit

def _valid(idx):
    v = getattr(idx, "_valid", None)
    if v is None:
        v = idx._valid = (set(idx.vocab) | set(L.CATEGORY_WORDS) | set(L.NEEDS) | set(L.POLICY_WORDS) | L.CHEAP | L.BEST | STOP | COLOR_WORDS
                          | set(idx.materials) | {"policy", "price", "stock", "rating", "colour", "color", "discount", "delivery", "shipping"})
    return v

def correct(t, idx):
    """Typo tolerance: 'runing'->'running', 'sneekers'->'sneakers'. Curated absent words (speaker, adidas) are never 'corrected' into stocked ones."""
    if len(t) < 6 or not t.isalpha(): return t
    V = _valid(idx)
    if t in V or stem(t) in V or t in L.ABSENT_HINTS or stem(t) in L.ABSENT_HINTS: return t
    if get_close_matches(t, L.ABSENT_HINTS, n=1, cutoff=0.8): return t
    m = get_close_matches(t, [v for v in V if v[:1] == t[:1] and len(v) >= 5 and abs(len(v) - len(t)) <= 2], n=1, cutoff=0.85)
    return m[0] if m else t

def parse(query, idx, state):
    q = norm(query)
    q = re.sub(r"\b(?:not|nahi|no)\s+(?:under|below|less than|upto|up to|within)\b", "above", q)     # "not under 5000" == at least 5000
    q = re.sub(r"\b(?:not|nahi|no)\s+(?:above|over|more than|exceeding)\b", "under", q)
    toks = [L.TYPOS.get(t, t) for t in (correct(t, idx) for t in tokens(q))]
    toks = [nlp.phonetic_fix(t, _valid(idx)) for t in toks]      # Hinglish phonetic spellings -> lexicon words
    P = {"raw": query, "toks": toks, "scope_out": False, "greeting": False}
    if not toks: P["empty"] = True; return P
    if re.match(L.GREETING, q): P["greeting"] = True; return P
    if re.search(L.SCOPE_OUT, q): P["scope_out"] = True; return P
    OV = {"bechte", "sell", "milta", "items", "products", "catalogue", "catalog", "available", "categories", "category", "milti", "milte"}
    if re.search(L.ABOUT, q) and not (set(toks) & (OV | set(L.CATEGORY_WORDS) | set(L.POLICY_WORDS))): P["about"] = True; return P
    P["used"] = bool(re.search(L.USED, q))
    # --- intent
    pol = [t for t in toks if t in L.POLICY_WORDS and t != "policy"]
    P["policy_words"] = pol
    P["ask"] = "price" if re.search(L.ASK_PRICE, q) else "stock" if re.search(L.ASK_STOCK, q) else "rating" if re.search(L.ASK_RATING, q) else None
    P["discovery"] = bool(re.search(L.DISCOVERY, q))
    # --- slots (new values; CLEAR sentinel removes)
    new = {}
    mx, mn = parse_price(q)
    if mx is not None: new["max_price"] = mx
    if mn is not None: new["min_price"] = mn
    if re.search(r"(no budget|budget nahi|koi limit nahi|no limit|any price|price (ka )?koi (issue|limit) nahi|kitna bhi)", q): new["max_price"] = new["min_price"] = CLEAR
    cols = canon_color(q, " ".join(toks))
    if len(cols) >= 1: new["color"] = cols[0]
    if re.search(r"(any colou?r|koi bhi colou?r|colou?r (koi )?(bhi|fark)|kisi bhi (rang|colou?r)|colou?r nahi)", q): new["color"] = CLEAR
    sz = parse_size(q)
    if sz: new["size"] = sz
    if re.search(r"(any size|size nahi|koi bhi size)", q): new["size"] = CLEAR
    mats = [t for t in toks if stem(t) in idx.materials or t in idx.materials]
    neg = re.findall(r"(?:forget|no|not|without|except|nahi chahiye|hatao)\s+(\w+)|(\w+)\s+(?:nahi chahiye|nahi|hatao|mat)", q)
    negs = {a or b for a, b in neg}
    for t in list(mats):
        if t in negs:    # "cotton nahi chahiye" / "not cotton": exclude that material (and drop any carried positive material)
            new["material"] = CLEAR; new["not_material"] = stem(t) if stem(t) in idx.materials else t; mats.remove(t)
    if mats: new["material"] = stem(mats[-1]) if stem(mats[-1]) in idx.materials else mats[-1]; new["not_material"] = CLEAR
    for c in cols:
        if c in negs or any(w in negs for w in COLORS[c]): new["color"] = CLEAR
    if re.search(r"\bin stock\b|\bstock mein\b|\bavailable\b.*\bonly\b", q) and not re.search(r"\bstock\b.*\b(hai|kya)\b\s*\?*$", q): new["in_stock"] = True
    if re.search(r"\b(out of stock|sold out|stock mein nahi|stock me nahi|unavailable)\b", q): new["out_of_stock"] = True; new.pop("in_stock", None)
    if re.search(r"\b(in stock|stock mein|stock me)\b", q) and "out_of_stock" not in new: new["out_of_stock"] = CLEAR
    P["new"] = new
    if new.get("out_of_stock") is True or new.get("in_stock"): P["discovery"] = True
    # --- terms
    exp, needs, cheap, best, pricey = [], [], False, False, False
    qstems = set()
    for t in toks:
        qstems.add(stem(t))
        if t in L.CATEGORY_WORDS and not (t in ("jute", "juta") and re.search(r"\b(material|bag|fabric|rope)\b", q)):
            for e in L.CATEGORY_WORDS[t]: qstems.add(stem(e)); exp.append(e)
        if t in L.NEEDS: needs.append(t); exp += L.NEEDS[t]
        if t in L.CHEAP: cheap = True
        if t in L.BEST: best = True
        if t in L.PRICEY: pricey = True
    P["needs"], P["cheap"], P["best"], P["pricey"] = needs, cheap, best, pricey
    cats = detect_categories(idx, qstems)
    P["categories"] = cats
    if P["used"] and not cats and not pol and not new.get("max_price"):   # "use kar liya hai?" = asking about returning a used item
        pol = ["return"]; P["policy_words"] = pol; P["toks"] = toks + ["return"]; P["used_item"] = True
    skip = set(L.POLICY_WORDS) | COLOR_WORDS | set(L.NEEDS) | set(L.CHEAP) | set(L.BEST) | set(L.CATEGORY_WORDS) | {"policy", "price", "cost", "kitna", "kitne", "daam", "rate", "mrp", "stock", "available", "rating", "ratings", "review", "reviews", "show", "options", "option", "suggest", "recommend", "list", "wala", "wali", "wale", "dikha", "dikhao", "dhundh", "chahiye", "kaisa", "kaisi", "milega", "morning", "colour", "color", "sell", "buy", "sale", "latest", "new", "good", "nice", "better", "need", "limit", "limits", "mat", "hatao", "chahiye", "about", "tell", "compare", "comparison", "info", "information", "detail", "details", "regarding", "items", "item", "konse", "kaunse", "kaun", "kon", "konsa", "konsi", "which", "what"} | set(L.PRICEY) | L.FILLER
    core = [t for t in toks if t not in STOP and t not in skip and not re.fullmatch(r"[\d#]+[a-z]*", t) and not (t in mats) and t not in negs]
    P["core"] = core
    P["unknown"] = [t for t in core if not known(t, idx.vocab, idx.desc_vocab)]
    P["absent"] = [t for t in P["unknown"] if t in L.ABSENT_HINTS or get_close_matches(t, L.ABSENT_HINTS, n=1, cutoff=0.8)]   # brands/products we know we do not stock
    P["known_core"] = [t for t in core if t not in P["unknown"]]
    if not cats:   # "do you sell laptops?" must not be answered with 'Laptop Backpack' (word only appears as a modifier); real brands are exempt
        P["absent"] += [t for t in P["known_core"] if (t in L.ABSENT_HINTS or stem(t) in L.ABSENT_HINTS) and stem(t) not in idx.brands and t not in P["absent"]]
    # BM25 terms: known core + category stems + expansions + soft words
    terms = [stem(t) if stem(t) in idx.vocab else t for t in P["known_core"]] + exp + [t for t in needs] + [t for t in mats]
    for c in cats: terms += idx.cats[c]
    P["terms"] = [t for t in dict.fromkeys(terms) if t not in STOP]
    P["has_product"] = bool(cats or P["known_core"] or new.get("color") not in (None, CLEAR) or mats or new.get("not_material") or needs or cheap or best or pricey
                            or any(k in new for k in ("max_price", "min_price", "size", "out_of_stock")) and not pol)
    filt = P["discovery"] or any(k in new for k in ("max_price", "min_price", "color", "size")) or bool(mats)
    P["intent"] = "both" if pol and (cats or P["known_core"] or mats) and filt else "policy" if pol or "policy" in toks else "product"
    if "policy" in toks and not pol: P["policy_words"] = ["policy"]
    return P

def update_state(state, new, cats):
    """Slot memory. CLEAR removes a slot; category change resets category-specific slots (colour/size/material), budget carries."""
    out = dict(state)
    if cats and sorted(cats) != sorted(state.get("categories", [])):
        for k in ("color", "size", "material", "not_material", "terms"): out.pop(k, None)
        out["categories"] = list(cats)
    for k, v in new.items():
        if v == CLEAR: out.pop(k, None)
        elif v not in (None, "", False): out[k] = v
    return out
