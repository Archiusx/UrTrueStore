"""Scripted + hand-written labelled queries. Deterministic (seeded). 70/30 dev/hold-out split by id hash. NEVER tune on hold-out."""
import hashlib, random, re
from collections import defaultdict
SEED = 13
ANY = {"answer", "list", "clarify", "both"}

def split_of(cid): return "holdout" if int(hashlib.md5(f"{SEED}-{cid}".encode()).hexdigest(), 16) % 100 < 30 else "dev"

def build(products, sections):
    R = random.Random(SEED); cases = []; n = [0]
    def add(kind, turns, expect, **kw):
        n[0] += 1; cid = f"{kind}-{n[0]}"; cases.append({"id": cid, "kind": kind, "turns": turns if isinstance(turns, list) else [turns], "expect": expect, "split": split_of(cid), **kw})
    titles = defaultdict(int)
    for p in products: titles[p["title"].lower()] += 1
    uniq = [p for p in products if titles[p["title"].lower()] == 1 and len(re.findall(r"\w+", p["title"])) >= 3]
    for p in R.sample(uniq, 60):
        q = R.choice([f"{p['title']} price?", f"{p['title']} ka price kya hai", f"price of {p['title']}", f"how much is the {p['title']}"])
        add("exact", q, {"actions": {"answer"}, "pid": p["id"], "price": p["price"]})
    bycat = defaultdict(list)
    for p in products: bycat[p["category"]].append(p)
    def sing(c): return re.sub(r"s$", "", c.lower())
    for _ in range(60):
        cat = R.choice(list(bycat)); ps = bycat[cat]; p = R.choice(ps); col = R.choice(p["colors"] or ["blue"]); b = int(p["price"] // 500 * 500 + 1000)
        feasible = any(col in x["colors"] and x["price"] <= b for x in ps)
        add("filtered", R.choice([f"{col} {cat.lower()} under {b}", f"show me {cat.lower()} {col} under Rs {b}", f"{cat.lower()} {col} {b} tak"]),
            {"actions": ANY if feasible else ANY | {"refuse"}, "category": cat, "color": col, "max": b, "feasible": feasible})
    pairs = [(c, col) for c, ps in bycat.items() for col in {x for p in ps for x in p["colors"]} if sum(col in p["colors"] for p in ps) >= 2 and c in ("Running Shoes", "Casual Shoes", "Shirts", "T-Shirts", "Watches", "Sandals", "Backpacks")]
    for c, col in R.sample(pairs, min(40, len(pairs))):
        add("trap", R.choice([f"what's the price of the {col} {sing(c)}?", f"{col} {sing(c)} ka price kya hai", f"price of {col} {sing(c)}"]), {"actions": {"clarify"}, "min_ids": 2})
    absent = ["iPhone 15", "do you sell iPhones?", "MacBook Air", "PlayStation 5", "Samsung Galaxy S24", "AirPods Pro", "iPad", "Nike Air Jordan", "Adidas Ultraboost", "Sony television", "refrigerator", "OnePlus 12", "gaming laptop", "Canon camera", "Levi's 501 jeans", "Puma sneakers", "Xbox controller", "Dyson vacuum", "diamond ring", "sofa set"]
    vocab = {w for p in products for w in re.findall(r"[a-z]+", f"{p['title']} {p['category']} {p['brand']}".lower())}
    for q in absent:
        if not any(w in vocab for w in re.findall(r"[a-z]{4,}", q.lower()) if w not in ("sell", "pro", "plus", "ultra")): add("ooc", q, {"actions": {"refuse"}})
    for q in ["track my order", "mera order kab aayega", "where is my order", "payment kaise karun", "apply coupon code", "meri return request ka status", "login nahi ho raha", "cancel my order 1234", "order status", "mera account delete karo", "UPI se pay kar sakte hain?", "EMI available hai?"]:
        add("scope", q, {"actions": {"refuse"}})
    PQ = {"returns": ["return policy kya hai", "kitne din mein return hota hai?", "can I return an item after 5 days?", "refund kab milega", "wapas kar sakte hain kya"],
          "shipping": ["shipping charges?", "delivery kitne din mein hoti hai", "is COD available?", "free delivery kab milti hai"],
          "warranty": ["warranty kitne din ki hai", "headphones ki warranty?", "does warranty cover water damage?"],
          "exchanges": ["size exchange possible hai?", "can I exchange a watch?"], "cancellation": ["order cancel kar sakte hain dispatch ke baad?"]}
    for sec, qs in PQ.items():
        if sec in {s["id"] for s in sections}:
            for q in qs: add("policy", q, {"actions": {"policy"}, "section": sec})
    for _ in range(20):
        cat = R.choice(["Shirts", "T-Shirts", "Kurtas", "Sandals", "Backpacks", "Watches"]); b = R.choice([1000, 1500, 2000, 3000])
        add("mixed", R.choice([f"{cat.lower()} under {b}, can I return them?", f"show {cat.lower()} under {b} aur return policy bhi batao"]), {"actions": {"both"}, "section": "returns", "category": cat, "max": b})
    for q, cat in [("sasta joote size 8", "Shoes"), ("bhai 1500 tak koi mast waterproof ghadi dikha do", "Watches"), ("kala jute size 9 under 2k", "Shoes"), ("chappal monsoon ke liye 500 tak", "Sandals"),
                   ("halki si kurti chahiye garmi ke liye", "Kurtas"), ("neela t shirt 700 tak", "T-Shirts"), ("earphones sasta dikhao", "Headphones"), ("mast bag 2k tak", "Backpacks"),
                   ("kapde summer ke liye cotton", "Shirts"), ("ghadi kala 3k tak", "Watches"), ("powerbank 20000 wala", "Power Banks"), ("chashma 1000 ke andar", "Sunglasses")]:
        add("hinglish", q, {"actions": ANY})
    for q in ["halka shoes, morning jog ke liye", "halka shoes, morning jog ke liye, under 3k", "comfortable shoes for running", "monsoon ke liye kuch", "gym ke liye halka bag", "shaadi ke liye kurta", "office ke liye shirt"]:
        add("vague", q, {"actions": ANY})
    for _ in range(20):
        cat = R.choice(["Running Shoes", "Shirts", "Sandals", "T-Shirts", "Watches"]); p = R.choice(bycat[cat]); col = (p["colors"] or ["blue"])[0]; b = int(p["price"] // 500 * 500 + 1500)
        add("multiturn", [cat.lower(), f"under {b}", col], {"actions": ANY | {"refuse"}, "category": cat, "color": col, "max": b, "final": True})
    for _ in range(8):
        add("multiturn_clear", ["running shoes under 2000", "blue", "actually any color", "no budget limit"], {"actions": ANY, "category": "Running Shoes", "cleared": True})
    return cases
