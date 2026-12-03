"""SQLite (FTS5 + structured columns) + sparse char-ngram 'semantic' lane. Optional dense lane via provided embedder."""
import math, re, sqlite3
from collections import defaultdict
from .textutil import tokens, stem

def ngrams(text, n=3):
    out = []
    for w in tokens(text):
        w = f" {w} "
        out += [w[i:i + n] for i in range(max(1, len(w) - n + 1))]
    return out

class SparseIndex:
    def __init__(self, docs):
        df = defaultdict(int); tfs = []
        for d in docs:
            tf = defaultdict(int)
            for g in ngrams(d): tf[g] += 1
            tfs.append(tf)
            for g in tf: df[g] += 1
        N = len(docs); self.idf = {g: math.log(1 + N / c) for g, c in df.items()}
        self.post = defaultdict(list)
        for i, tf in enumerate(tfs):
            w = {g: (1 + math.log(c)) * self.idf[g] for g, c in tf.items()}
            norm = math.sqrt(sum(v * v for v in w.values())) or 1.0
            for g, v in w.items(): self.post[g].append((i, v / norm))
    def search(self, text, limit=300):
        tf = defaultdict(int)
        for g in ngrams(text):
            if g in self.idf: tf[g] += 1
        if not tf: return []
        q = {g: (1 + math.log(c)) * self.idf[g] for g, c in tf.items()}
        qn = math.sqrt(sum(v * v for v in q.values())) or 1.0
        sc = defaultdict(float)
        for g, qv in q.items():
            for i, dv in self.post[g]: sc[i] += qv / qn * dv
        return sorted(sc.items(), key=lambda x: -x[1])[:limit]

class Index:
    def __init__(self, products, sections):
        self.P = products; self.by_id = {p["id"]: p for p in products}; self.id_lc = {p["id"].lower(): p["id"] for p in products}
        self.brands = {stem(t) for p in products for t in tokens(p["brand"])}
        self.sections = sections; self.sec_by_id = {s["id"]: s for s in sections}
        db = self.db = sqlite3.connect(":memory:", check_same_thread=False)
        db.execute("create table p(i integer primary key, category text, price real, stock int, colors text, sizes text, materials text)")
        db.execute("create virtual table f using fts5(title, category, brand, attrs, description, tokenize='porter unicode61')")
        vocab, cats = set(), {}
        for i, p in enumerate(products):
            db.execute("insert into p values(?,?,?,?,?,?,?)", (i, p["category"], p["price"], -1 if p["stock"] is None else int(p["stock"]),
                       f" {' '.join(p['colors'])} ", f" {' '.join(p['sizes'])} ", f" {' '.join(p['materials'])} "))
            db.execute("insert into f(rowid,title,category,brand,attrs,description) values(?,?,?,?,?,?)",
                       (i, p["title"], p["category"], p["brand"], p["attr_text"], p["description"]))
            for t in tokens(f"{p['title']} {p['category']} {p['brand']} {p['attr_text']}"): vocab.add(stem(t))
            cats.setdefault(p["category"], [stem(t) for t in tokens(p["category"])])
        db.commit()
        self.vocab, self.cats = vocab, cats
        self.desc_vocab = {stem(t) for p in products for t in tokens(p["description"])}   # words only seen in descriptions (sole, grip...): known soft terms, never hard filters
        self.sparse = SparseIndex([f"{p['title']} {p['title']} {p['category']} {p['brand']} {p['description']}" for p in products])
        self.materials = {m for p in products for m in p["materials"]}
        self.dense = None   # set by embed.attach_dense(index) when the provided embedder is available

    def candidates(self, f):
        w, a = [], []
        if f.get("categories"): w.append(f"category in ({','.join('?' * len(f['categories']))})"); a += f["categories"]
        if f.get("max_price") is not None: w.append("price<=?"); a.append(f["max_price"])
        if f.get("min_price") is not None: w.append("price>=?"); a.append(f["min_price"])
        if f.get("in_stock"): w.append("stock=1")
        if f.get("out_of_stock"): w.append("stock=0")
        for key, col in (("color", "colors"), ("size", "sizes"), ("material", "materials")):
            if f.get(key): w.append(f"{col} like ?"); a.append(f"% {str(f[key]).lower()} %")
        if f.get("not_material"): w.append("materials not like ?"); a.append(f"% {str(f['not_material']).lower()} %")
        q = "select i from p" + (" where " + " and ".join(w) if w else "")
        return {r[0] for r in self.db.execute(q, a)}

    def bm25(self, terms, limit=6000):
        terms = [t for t in dict.fromkeys(terms) if re.fullmatch(r"[a-z0-9]+", t)]
        if not terms: return []
        q = " OR ".join(f'"{t}"' for t in terms)
        return [(r[0], -r[1]) for r in self.db.execute("select rowid, bm25(f,6,3,3,2,1) s from f where f match ? order by s limit ?", (q, limit))]

    def cos(self, text, limit=300):
        if self.dense is not None:
            r = self.dense(text, limit)
            if r: return r
        return self.sparse.search(text, limit)
