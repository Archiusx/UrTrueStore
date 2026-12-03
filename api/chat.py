"""Vercel Python function. POST /api/chat {message, state} -> {reply, action, state, cited, trace}. Stateless: the browser holds session memory.
Exposes BOTH a WSGI `app` (new Vercel Python runtime: entrypoint "api.chat:app") and a legacy `handler` class (older api/*.py style).
`app` also serves public/index.html on "/" so the site works even when Vercel treats the whole repo as one Python app."""
import json, sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sachkart.engine import SachKart

_bot = None
def bot():
    global _bot
    if _bot is None: _bot = SachKart.from_files(ROOT / "data" / "catalogue.json", ROOT / "data" / "policy.txt")   # built once per warm instance
    return _bot

def health():
    from sachkart import groq
    b = bot(); return {"ok": True, "products": len(b.idx.P), "policy_sections": [s["id"] for s in b.idx.sections], "groq_key_set": groq.enabled(), "groq_models": groq.models(), "groq_last_error": groq.LAST_ERROR}

def answer(raw):
    try:
        d = json.loads(raw or b"{}")
        msg = str(d.get("message", ""))[:500]; st = d.get("state") if isinstance(d.get("state"), dict) else {}
        return 200, bot().ask(msg, st)
    except Exception as e:
        return 500, {"reply": "Server error; please retry.", "action": "error", "error": str(e)[:200], "state": {}}

CORS = [("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Headers", "content-type"), ("Access-Control-Allow-Methods", "POST, GET, OPTIONS")]

def app(environ, start_response):          # WSGI
    method, path = environ.get("REQUEST_METHOD", "GET"), environ.get("PATH_INFO", "/")
    def out(code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, default=str).encode()
        start_response(f"{code} OK" if code < 300 else f"{code} ERR", [("Content-Type", ctype), ("Content-Length", str(len(b)))] + CORS); return [b]
    if method == "OPTIONS": return out(204, b"")
    if path.rstrip("/").endswith("/api/chat") or path.rstrip("/") == "/api/chat":
        if method == "POST":
            n = int(environ.get("CONTENT_LENGTH") or 0); code, obj = answer(environ["wsgi.input"].read(n)); return out(code, obj)
        return out(200, health())
    if method == "GET" and path in ("/", "/index.html"):
        return out(200, (ROOT / "public" / "index.html").read_bytes(), "text/html; charset=utf-8")
    return out(404, {"error": "not found"})

class handler(BaseHTTPRequestHandler):      # legacy style
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        for k, v in CORS: self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in CORS: self.send_header(k, v)
        self.end_headers()
    def do_GET(self): self._send(200, health())
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); code, obj = answer(self.rfile.read(n)); self._send(code, obj)
