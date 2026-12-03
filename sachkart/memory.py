"""Default conversation memory in SQLite (index.db). Keyed by session id; stores each turn's slots, shown products and policy topic.
Vercel's bundle is read-only, so the DB falls back to /tmp (lasts while the instance is warm); locally/on a VM it is data/index.db.
Memory only supplies CONTEXT (slots, which products were just shown); it is never a source of facts."""
import json, os, re, sqlite3, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_conn = None; _mem = {}

def _db():
    global _conn
    if _conn is not None: return _conn
    for p in (os.environ.get("SACHKART_DB"), str(ROOT / "data" / "index.db"), os.path.join(tempfile.gettempdir(), "index.db")):
        if not p: continue
        try:
            c = sqlite3.connect(p, check_same_thread=False, timeout=3)
            c.execute("CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY AUTOINCREMENT, sid TEXT, ts REAL, query TEXT, action TEXT, state TEXT, shown TEXT, topic TEXT)")
            c.execute("CREATE INDEX IF NOT EXISTS i_sid ON turns(sid, id)"); c.commit(); _conn = c; return c
        except Exception: continue
    _conn = False; return False

def clean_sid(s): return re.sub(r"[^A-Za-z0-9_-]", "", str(s or ""))[:48]

def recall(sid, n=4):
    """-> {"state","shown","turns","topic"} for the session (empty if new)."""
    out = {"state": {}, "shown": [], "turns": [], "topic": None}
    if not sid: return out
    c = _db()
    try:
        rows = c.execute("SELECT query,action,state,shown,topic FROM turns WHERE sid=? ORDER BY id DESC LIMIT ?", (sid, n)).fetchall() if c else list(reversed(_mem.get(sid, [])))[:n]
    except Exception: rows = []
    if not rows: return out
    q, a, st, sh, tp = rows[0]
    try: out["state"] = json.loads(st or "{}"); out["shown"] = json.loads(sh or "[]")
    except Exception: pass
    out["topic"] = tp; out["turns"] = [{"q": r[0], "a": r[1]} for r in reversed(rows)]
    return out

def remember(sid, query, result):
    if not sid: return
    shown = (result.get("cited") or {}).get("products", [])
    topic = ((result.get("cited") or {}).get("sections") or [None])[0]
    row = (sid, time.time(), query[:300], result.get("action"), json.dumps(result.get("state") or {}), json.dumps(shown[:6]), topic)
    c = _db()
    try:
        if c:
            c.execute("INSERT INTO turns(sid,ts,query,action,state,shown,topic) VALUES(?,?,?,?,?,?,?)", row)
            c.execute("DELETE FROM turns WHERE ts < ?", (time.time() - 7 * 86400,)); c.commit()
        else: _mem.setdefault(sid, []).append(row[2:])
    except Exception: pass

ORD = {"pehla": 0, "pehli": 0, "first": 0, "1st": 0, "dusra": 1, "doosra": 1, "dusri": 1, "second": 1, "2nd": 1, "teesra": 2, "tisra": 2, "third": 2, "3rd": 2,
       "chautha": 3, "fourth": 3, "4th": 3, "last": -1, "aakhri": -1, "akhri": -1}
REF = re.compile(r"\b(uska|iska|isme|usme|ye wala|yeh wala|wo wala|woh wala|this one|that one|isko|usko)\b")

def resolve(query, shown):
    """'pehla wala kitne ka hai' -> 'P4477 kitne ka hai' using the products shown last turn. Returns (query, resolved_id or None)."""
    if not shown or re.search(r"\b[pP]\d{3,6}\b", query): return query, None
    q = query.lower()
    for w, i in ORD.items():
        if re.search(rf"\b{w}\b", q) and re.search(r"\b(wala|wali|wale|one|option|product|item|shoe|shoes|vala)\b|\bka\b|\bkitne\b|\bprice\b|\bdetail", q):
            try: pid = shown[i]
            except IndexError: continue
            return re.sub(rf"\b{w}\b\s*(wala|wali|wale|vala|one|option)?", pid, query, flags=re.I, count=1), pid
    if REF.search(q) and len(shown) == 1: return REF.sub(shown[0], query, count=1), shown[0]
    return query, None
