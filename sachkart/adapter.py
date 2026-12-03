"""adapter.py: the ONLY file that knows the real catalogue schema and citation format.
Hour 0: open the real files + evaluate.py, adjust ALIASES / CITE_* (config.py) and run tests/test_adapter."""
import csv, json, re
from pathlib import Path
from . import config
from .textutil import canon_color, canon_sizes, canon_stock, canon_price, tokens

ALIASES = {
    "id": ["id", "product_id", "sku", "pid", "productid"],
    "title": ["title", "name", "product_name", "product_title"],
    "description": ["description", "desc", "details", "product_description"],
    "attributes": ["attributes", "specs", "specifications", "attrs"],
    "price": ["price", "selling_price", "sale_price", "mrp", "price_inr"],
    "stock": ["stock", "stock_status", "availability", "in_stock"],
    "category": ["category", "cat", "product_category", "categories"],
    "rating": ["rating", "ratings", "avg_rating", "rating_avg"],
    "rating_count": ["rating_count", "reviews", "num_ratings", "review_count", "ratings_count"],
}
MATERIALS = ["cotton", "polyester", "leather", "nylon", "rubber", "silk", "wool", "denim", "linen", "canvas",
             "steel", "plastic", "mesh", "synthetic", "viscose", "rayon", "silicone", "foam", "fleece", "suede"]

def format_citation(kind, raw_id):
    return (config.CITE_POLICY if kind == "POL" else config.CITE_PRODUCT).format(id=raw_id)

def citation_regexes():
    def rx(fmt): return re.compile(re.escape(fmt).replace(re.escape("{id}"), r"(?P<id>[^\]\)\s]{1,80})"))
    return rx(config.CITE_PRODUCT), rx(config.CITE_POLICY)

def _pick(row, key):
    low = {str(k).strip().lower(): v for k, v in row.items()}
    for a in ALIASES[key]:
        if a in low and low[a] not in (None, ""): return low[a]
    return None

def parse_attrs(v):
    if isinstance(v, dict): return {str(k).lower(): str(x) for k, x in v.items()}
    if v is None: return {}
    s = str(v).strip()
    if s.startswith("{"):
        try: return {str(k).lower(): str(x) for k, x in json.loads(s).items()}
        except Exception: pass
    out = {}
    for part in re.split(r"[;|\n]", s):
        m = re.match(r"\s*([^:=]+)[:=](.*)", part)
        if m: out[m.group(1).strip().lower()] = m.group(2).strip()
    return out

def normalize(row):
    attrs = parse_attrs(_pick(row, "attributes"))
    title = str(_pick(row, "title") or "").strip()
    desc = str(_pick(row, "description") or "").strip()
    cat = str(_pick(row, "category") or "").strip()
    price = canon_price(_pick(row, "price")) if _pick(row, "price") is not None else None
    colour_attr = attrs.get("colour") or attrs.get("color")
    colors = canon_color(colour_attr) or canon_color(title, desc)
    size_raw = attrs.get("size") or attrs.get("sizes") or attrs.get("available sizes") or attrs.get("available_sizes")
    if not size_raw:
        m = re.search(r"sizes?\s*[:\-]\s*([A-Za-z0-9 ,/\.]+)", desc)
        size_raw = m.group(1) if m else ""
    attr_text = "; ".join(f"{k}: {v}" for k, v in attrs.items())
    blob = f"{title} {desc} {attr_text}".lower()
    mats = sorted({m for m in MATERIALS if re.search(rf"\b{m}\b", blob)})
    rating = _pick(row, "rating")
    rc = _pick(row, "rating_count")
    stock_raw = _pick(row, "stock")
    return {
        "id": str(_pick(row, "id")).strip(), "title": title, "description": desc, "attrs": attrs, "attr_text": attr_text,
        "price": price, "stock": canon_stock(stock_raw) if stock_raw is not None else None, "stock_raw": str(stock_raw or ""),
        "category": cat, "rating": float(rating) if rating not in (None, "") else None,
        "rating_count": int(float(rc)) if rc not in (None, "") else None,
        "colors": colors, "sizes": canon_sizes(size_raw), "materials": mats,
        "brand": attrs.get("brand") or (title.split()[0] if title else ""),
    }

def load_catalogue(path):
    p = Path(path); rows = []
    if p.suffix == ".csv":
        with open(p, newline="", encoding="utf-8") as f: rows = list(csv.DictReader(f))
    elif p.suffix == ".jsonl":
        rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    else:
        d = json.load(open(p, encoding="utf-8"))
        rows = d if isinstance(d, list) else d.get("products", d.get("items", []))
    out, seen = [], set()
    for r in rows:
        n = normalize(r)
        if not n["id"] or not n["title"] or n["price"] is None or n["id"] in seen: continue   # drop unusable rows, never invent
        seen.add(n["id"]); out.append(n)
    return out

_HEAD = re.compile(r"^\s*(?:#+\s*|section\s*\d+\s*[:.\-]?\s*|\d+[.)]\s+)?([A-Za-z][A-Za-z &/,\-]{2,60}?)\s*:?\s*$", re.I)
def load_policy(path):
    """Split plain-text policy into WHOLE sections (exceptions often sit in the next sentence)."""
    text = Path(path).read_text(encoding="utf-8")
    lines = text.splitlines(); secs, cur = [], None
    def is_head(i):
        l = lines[i].strip()
        if not l or len(l) > 70 or l.endswith("."): return False
        nxt = next((x.strip() for x in lines[i + 1:i + 3] if x.strip()), "")
        return bool(nxt) and (l.isupper() or re.match(r"^(#+|section|\d+[.)])", l, re.I) or (l.istitle() and len(l.split()) <= 6)) and bool(_HEAD.match(l))
    for i, l in enumerate(lines):
        if is_head(i):
            title = _HEAD.match(l.strip()).group(1).strip()
            cur = {"id": re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-"), "title": title, "text": ""}
            secs.append(cur)
        elif cur is not None and l.strip():
            cur["text"] += (" " if cur["text"] else "") + l.strip()
    if not secs:
        for i, para in enumerate(p for p in re.split(r"\n\s*\n", text) if p.strip()):
            secs.append({"id": f"section-{i+1}", "title": f"Section {i+1}", "text": " ".join(para.split())})
    return [s for s in secs if s["text"]]
