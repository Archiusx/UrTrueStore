"""Templates: every fact (price, stock, rating, policy text) is copied from the data row with its citation. No LLM here."""
import re
from .adapter import format_citation as cite
from .textutil import fmt_price

def stock_txt(p):
    if p["stock_raw"]: return p["stock_raw"]
    return {True: "In stock", False: "Out of stock", None: "stock status not specified"}[p["stock"]]

def rating_txt(p):
    if p["rating"] is None: return "no ratings yet"
    return f"{p['rating']:g}/5" + (f" ({p['rating_count']} reviews)" if p["rating_count"] else "")

def line(p):
    return f"• {p['title']} — {fmt_price(p['price'])} {cite('P', p['id'])} | {stock_txt(p)} | {rating_txt(p)}"

def snippet(p, n=170):
    d = p["description"]
    if d.lower().startswith(p["title"].lower()): d = d[len(p["title"]):].lstrip(" .:-")
    if len(d) <= n: return d
    return d[:n].rsplit(" ", 1)[0] + "…"

def card(p, ask=None, size=None):
    head = {"price": f"{p['title']} ka price {fmt_price(p['price'])} hai {cite('P', p['id'])}.",
            "stock": f"{p['title']}: {stock_txt(p)} {cite('P', p['id'])}.",
            "rating": f"{p['title']}: rating {rating_txt(p)} {cite('P', p['id'])}."}.get(ask)
    if not head: head = f"{p['title']} — {fmt_price(p['price'])} {cite('P', p['id'])}."
    out = [head, f"Stock: {stock_txt(p)} | Rating: {rating_txt(p)} | Category: {p['category']}"]
    a = p["attrs"]; bits = [f"{k.title()}: {a[k]}" for k in ("brand", "colour", "color", "material", "size", "sizes") if k in a]
    if bits: out.append(" | ".join(bits))
    if size:
        out.append(f"Size {size}: listed in the product data." if size in p["sizes"] else f"Size {size}: cannot be confirmed from the structured data (listed: {', '.join(p['sizes']) or 'not specified'}).")
    s = snippet(p)
    if s: out.append(f"Description: {s}")
    return "\n".join(out)

def differs(top):
    d = [h for h, f in (("brand", lambda x: x["brand"]), ("colour", lambda x: ",".join(x["colors"])), ("price", lambda x: x["price"]),
                        ("category", lambda x: x["category"])) if len({f(x) for x in top}) > 1]
    return d

def list_reply(top, total, header):
    body = "\n".join(line(p) for p in top)
    more = f"\n(Showing {len(top)} of {total} matches.)" if total > len(top) else ""
    return f"{header}\n{body}{more}\nKisi ek ki details chahiye to naam ya ID bata dijiye."

def clarify_reply(top, total):
    body = "\n".join(line(p) for p in top)
    d = ", ".join(differs(top)) or "model"
    more = f" (showing {len(top)} of {total})" if total > len(top) else ""
    return (f"{total} products match, aur unke prices alag hain, isliye main guess nahi karunga. Kaun sa chahiye{more}? They differ by {d}:\n{body}")

def refuse_oot(term, cats):
    t = f"'{term}'" if term else "Yeh"
    return (f"Sorry, {t} hamare catalogue mein nahi hai (we don't have that in our catalogue). Main sirf catalogue ke products aur store policy se jawab deta hoon, "
            f"isliye guess nahi karunga. Categories jo available hain: {', '.join(cats)}.")

def refuse_nomatch(filters_txt, cats):
    return (f"Maine dhundha lekin in filters ke saath koi product nahi mila ({filters_txt}). Catalogue mein nahi hai to main bana ke nahi bataunga. "
            f"Filters thode loose karke dobara try karein. Categories: {', '.join(cats)}.")

SCOPE = ("Order tracking, account, payment ya coupon ka access mere paas nahi hai (no user account, order history or payment here). "
         "Main product catalogue aur store policy (returns, shipping, warranty) ke baare mein help kar sakta hoon.")
GREET = "Namaste! Main SachKart hoon. Product ya store policy ke baare mein poochiye, jaise 'blue running shoes' ya 'return policy kya hai'."
EMPTY = "Kya dhundh rahe hain? Product ka naam, category ya budget bataiye."

def ask_category(cats):
    return f"Sasta ya best kis cheez mein chahiye? Category bataiye (jaise {', '.join(cats)}), phir main prices ke saath dikhata hoon."

def browse(cats):
    return ("Main aapki query se koi product pakad nahi paya, guess nahi karunga. Hamare catalogue mein yeh categories hain: " + ", ".join(cats)
            + ". Category ka naam, budget ya colour bataiye, jaise 'blue running shoes'.")

def id_missing():
    return "Aapne jo product ID di hai woh hamare catalogue mein nahi mili, isliye main iski details nahi de sakta. Product ka naam ya category bata dijiye."

def overview(stats, total):
    """Catalogue overview: every category with its product count and its cheapest / dearest listed item (each price carries its product citation)."""
    rows = []
    for cat in sorted(stats):
        s = stats[cat]; lo, hi = s["min"], s["max"]
        rows.append(f"• {cat} ({s['n']} products) — from {fmt_price(lo['price'])} {cite('P', lo['id'])} to {fmt_price(hi['price'])} {cite('P', hi['id'])}")
    return (f"Hamare catalogue mein {total} products hain, {len(stats)} categories mein:\n" + "\n".join(rows)
            + "\nKisi category ka naam bataiye (jaise 'blue running shoes'), main options prices ke saath dikhata hoon.")

def policy_block(secs):
    out = []
    for s in secs:
        out.append(f"Policy — {s['title']} {cite('POL', s['id'])}:\n{s['text']}")
    return "\n\n".join(out)

def policy_missing():
    return "Yeh baat hamari store policy text mein nahi mili, isliye main iska jawab nahi de sakta. Policy returns, exchanges, shipping, warranty aur cancellation cover karti hai."

ABOUT = ("Main SachKart hoon, is store ka catalogue assistant. Main products dhundhne (budget, colour, size ke saath), price/stock/rating batane aur "
         "store policy (returns, shipping, warranty) samjhane mein madad karta hoon. Jo catalogue mein nahi hai wo main nahi bolta. Jaise: 'halka shoes under teen hazaar'.")
def ask_category_budget(cats, hint=""):
    return (f"{hint}Kis cheez ke liye? Category bataiye, jaise {', '.join(cats)}; main wahi filter laga ke dikhata hoon.")
