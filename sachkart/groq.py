"""Groq (hosted LLM) layer. Reads GROQ_API_KEY from the environment (Vercel -> Settings -> Environment Variables).

The LLM is NEVER the source of a fact. It has exactly two jobs, both fenced by code:
  1. understand(): turn a code-mixed message into a small JSON of search slots. Every slot is validated against the
     catalogue (category names, colours, materials, vocabulary, numbers that literally appear in the shopper's text).
     The engine then re-runs its own deterministic pipeline on a canonical query built ONLY from validated slots.
  2. narrate(): write one short lead-in sentence. It must contain no digits / currency / brackets and every content word
     must already occur in the shopper's query or in the catalogue/policy rows being shown. Otherwise it is dropped.
All prices, stock, ratings, policy text and citations still come from code (compose.py) and pass audit.py.
Any Groq failure (no key, 429, timeout, bad JSON, rejected output) -> silently falls back to the deterministic reply."""
import json, os, re, time, urllib.error, urllib.request
from .textutil import tokens, stem, norm

API = "https://api.groq.com/openai/v1/chat/completions"
LAST_ERROR = None
_bad = {}          # model -> unix time until which it is skipped (404 / decommissioned / rate-limited)

def enabled():
    return bool(os.environ.get("GROQ_API_KEY", "").strip()) and os.environ.get("SACHKART_GROQ", "1") != "0"

def narrate_enabled():
    return enabled() and os.environ.get("GROQ_NARRATE", "0") == "1"

def models():
    raw = os.environ.get("GROQ_MODELS") or os.environ.get("GROQ_MODEL") or "llama-3.1-8b-instant,llama-3.3-70b-versatile"
    return [m.strip() for m in raw.split(",") if m.strip()]

def chat(messages, max_tokens=120, json_mode=False, timeout=None):
    """-> {"text", "tokens", "ms", "model"} or None. Never raises."""
    global LAST_ERROR
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key: LAST_ERROR = "no GROQ_API_KEY"; return None
    timeout = timeout or float(os.environ.get("GROQ_TIMEOUT", "4.5"))
    for model in models():
        if _bad.get(model, 0) > time.time(): continue
        body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
        if json_mode: body["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(API, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "application/json",
            "User-Agent": "SachKart/1.0 (grounded-shopping-assistant)"})   # default Python-urllib UA is blocked by Groq's CDN (error 1010)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: d = json.loads(r.read().decode("utf-8"))
            text = d["choices"][0]["message"]["content"] or ""
            LAST_ERROR = None
            return {"text": text, "tokens": int((d.get("usage") or {}).get("total_tokens") or 0),
                    "ms": round((time.perf_counter() - t0) * 1000, 1), "model": model}
        except urllib.error.HTTPError as e:
            LAST_ERROR = f"{model}: HTTP {e.code}"
            if e.code in (400, 404): _bad[model] = time.time() + 900          # model removed / bad request: try the next model
            elif e.code == 429: _bad[model] = time.time() + 20
            elif e.code in (401, 403): return None                           # bad key: retrying other models will not help
        except Exception as e:
            LAST_ERROR = f"{model}: {type(e).__name__}"
            return None                                                      # timeout/network: do not burn the function's time budget
    return None

# --------------------------------------------------------------------------------------------- understanding
SYS_UNDERSTAND = """Parse a Hinglish shopper message for a product search. Output ONE JSON object, no prose. Never invent products.
intent: product|catalogue(what do you sell)|policy|not_sold(asks for item/brand outside CATEGORIES)|out_of_scope(order/account/payment/coupon)|about(asks about the bot itself or small talk)|chitchat(greeting/thanks)
category: exactly one of CATEGORIES or null; keywords: <=3 english product words; color: COLORS or null; material: MATERIALS or null
need: <=2 of lightweight,waterproof,comfortable,durable,breathable,thick; max_price,min_price: rupees stated by shopper; ask: price|stock|rating|null
policy_topic: returns|exchanges|shipping|warranty|cancellation|null; unsupported_item: string or null
"used/opened item return" -> policy returns. Context holds earlier slots; omit slots the message does not change.
CATEGORIES: {cats}
COLORS: {colors}
MATERIALS: {mats}
"nile joote 2000 tak"->{{"intent":"product","keywords":["shoes"],"color":"blue","max_price":2000}}
"tu kya krega"->{{"intent":"about"}} "use kar liya wapas?"->{{"intent":"policy","policy_topic":"returns"}} "iphone chahiye"->{{"intent":"not_sold","unsupported_item":"iphone"}}"""

POLICY_TOPICS = {"returns", "exchanges", "shipping", "warranty", "cancellation"}
INTENTS = {"catalogue", "product", "policy", "not_sold", "out_of_scope", "chitchat", "about"}
NEED_OK = {"lightweight", "waterproof", "comfortable", "durable", "breathable", "thick"}
_cache = {}

def _num_ok(v, query):
    """A price slot is accepted only if its digits literally appear in the (normalised) shopper text."""
    try: v = float(v)
    except Exception: return None
    if v <= 0: return None
    nums = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", norm(query))}
    return v if v in nums or (v % 1000 == 0 and v / 1000 in nums) else None

def clean(d, query, cat_names, idx):
    """Validate the LLM JSON against the catalogue. Anything unverifiable is dropped, never trusted."""
    from .textutil import COLORS
    if not isinstance(d, dict): return None
    out = {"intent": d.get("intent") if d.get("intent") in INTENTS else None}
    if not out["intent"]: return None
    lc = {c.lower(): c for c in cat_names}
    cat = str(d.get("category") or "").strip().lower(); out["category"] = lc.get(cat)
    kw = d.get("keywords") if isinstance(d.get("keywords"), list) else []
    ok = []
    for k in kw[:6]:
        k = str(k).lower().strip()
        if re.fullmatch(r"[a-z][a-z\-]{2,20}", k) and (stem(k) in idx.vocab or stem(k) in idx.desc_vocab): ok.append(k)
    out["keywords"] = list(dict.fromkeys(ok))[:4]
    c = str(d.get("color") or "").lower().strip(); out["color"] = c if c in COLORS else None
    m = str(d.get("material") or "").lower().strip(); out["material"] = m if m in idx.materials else None
    nd = d.get("need") if isinstance(d.get("need"), list) else []
    out["need"] = [n for n in (str(x).lower() for x in nd[:2]) if n in NEED_OK]
    out["max_price"] = _num_ok(d.get("max_price"), query); out["min_price"] = _num_ok(d.get("min_price"), query)
    a = str(d.get("ask") or "").lower(); out["ask"] = a if a in ("price", "stock", "rating") else None
    t = str(d.get("policy_topic") or "").lower(); out["policy_topic"] = t if t in POLICY_TOPICS else None
    u = re.sub(r"[^a-z0-9 \-]", "", str(d.get("unsupported_item") or "").lower())[:40].strip(); out["unsupported_item"] = u or None
    return out

def understand(query, cat_names, state, idx):
    """-> (validated dict or None, tokens, ms, model)"""
    from .textutil import COLORS
    sys_p = _sys_understand(cat_names, sorted(COLORS), sorted(idx.materials))
    ctx = {k: state[k] for k in ("categories", "max_price", "color", "material") if state and state.get(k)}
    ck = (norm(query)[:200], json.dumps(ctx, sort_keys=True))
    if ck in _cache: return _cache[ck], 0, 0, None      # cached: 0 tokens
    r = chat([{"role": "system", "content": sys_p},
              {"role": "user", "content": json.dumps({"message": query[:300], "context": ctx}, ensure_ascii=False)}], max_tokens=90, json_mode=True)
    if not r: return None, 0, 0, None
    try:
        raw = r["text"]; d = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    except Exception: return None, r["tokens"], r["ms"], r["model"]
    res = clean(d, query, cat_names, idx)
    if res:
        if len(_cache) > 300: _cache.pop(next(iter(_cache)))
        _cache[ck] = res
    return res, r["tokens"], r["ms"], r["model"]

def _sys_understand(cats, colors, mats):
    return SYS_UNDERSTAND.format(cats=", ".join(cats), colors=", ".join(colors), mats=", ".join(mats))

def canonical(d):
    """Canonical English query built ONLY from validated slots; fed back into the deterministic engine."""
    if d["intent"] == "policy": return f"{d['policy_topic']} policy" if d.get("policy_topic") else None
    if d["intent"] != "product": return None
    core = d.get("category") or " ".join(d.get("keywords") or [])
    if not core: return None
    parts = []
    if d.get("ask"): parts.append({"price": "price of", "stock": "is stock available for", "rating": "rating of"}[d["ask"]])
    parts += [x for x in (d.get("color"), d.get("material")) if x]
    parts += list(d.get("need") or [])
    parts.append(core)
    if d.get("max_price"): parts.append(f"under {d['max_price']:g}")
    if d.get("min_price"): parts.append(f"above {d['min_price']:g}")
    return " ".join(parts)

# --------------------------------------------------------------------------------------------- narration
GLUE = set("""this that these those here there with from have has had will would could should shall about above below under over after before between
also than then them they their what when where which while whom whose into onto upon your yours you are were been being does did doing done and but for nor not off out
too very just only some such more most other another each every both either neither many much few any all can may might must now still yet already again once
found find finding search searching looking look show showing shown shows list listing option options product products item items catalogue catalog category categories
matching match matches matched following selected available availability stock price prices priced cheapest lowest budget range rating ratings rated reviews review store policy policies
section sections detail details information help please choose pick prefer specific exact clarify clear confirm tell share mention narrow model models name names brand brands
color colour colours colors size sizes need needs want wants like based according data listed ordered sorted order first below clearly ask asking question type types kind kinds
aapke aapki aapka aap aapko apne apni apna hamare hamari hamara humare main mein mujhe tumhe yeh yah woh wahi kuch kaun kaunsa kaunsi konsa konsi konse kaise kyun kyunki lekin magar aur
toh bhi hain hoga hogi honge raha rahi rahe karna karein kijiye kijie kare kar karke karo dikha dikhaye dikhata dikhaiye dikhao diye diya mile mila mili milta milti milte milega
bataiye batao bataye bata batana chahiye chahta chahte dhundh dhoondh dhundha dhundhe nahi nahin sirf bas abhi pehle phir sabse thoda thodi zyada saath liye andar upar neeche
wala wale wali koi kisi jaise jaisa jaisi isliye isme usme inme unme inka inki unka unki sawal jawab jankari pasand sakte sakta sakti chuniye chunein batayein dekhein dekhiye dekho
sabhi saare poora poori pura madad namaste sasta sasti mehenga yahan neeche upar niche""".split())

BAD_NARR = re.compile(r"[\d₹\[\]<>{}@#*_`]|https?:|\bRs\b", re.I)

def narr_ok(text, allowed_text):
    """Lexical grounding: no digits/currency/brackets; every word of 4+ letters must already be in the shopper query or shown rows."""
    if not text or len(text) > 240 or "\n" in text.strip() or BAD_NARR.search(text): return False, "format"
    allowed = {stem(t) for t in tokens(allowed_text)} | {stem(g) for g in GLUE} | GLUE
    for w in re.findall(r"[A-Za-z]{4,}", text):
        w = w.lower()
        if w not in allowed and stem(w) not in allowed: return False, f"word:{w}"
    return True, None

SYS_NARR = """You write the opening line of a shopping-assistant reply. The facts, prices and product cards are added separately by code, so write ONLY one or two short sentences (max 30 words) that introduce them.
Rules: reply in the shopper's own style (Hinglish if they used Hindi words, otherwise English). Use NO digits, NO currency symbols, NO brackets. Never mention a product feature, material, use-case, quality or opinion unless that exact word is in FACTS. Never promise anything. Output the sentence only."""

def narrate(query, action, titles, cats, extra=""):
    facts = f"shopper_message: {query[:200]}\nreply_type: {action}\ncategories: {', '.join(cats[:4]) or '-'}\nproducts_shown: {'; '.join(titles[:4]) or '-'}\n{extra}".strip()
    r = chat([{"role": "system", "content": SYS_NARR}, {"role": "user", "content": "FACTS:\n" + facts}], max_tokens=70)
    if not r: return None, 0, 0, None, "no-response"
    text = re.sub(r"\s+", " ", r["text"]).strip().strip('"')
    ok, why = narr_ok(text, facts + " " + query)
    return (text if ok else None), r["tokens"], r["ms"], r["model"], why
