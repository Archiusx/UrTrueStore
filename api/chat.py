"""Vercel serverless function: POST /api/chat {message, state} -> {reply, action, state, cited, trace}. Stateless: the browser holds session memory."""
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

class handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "content-type"); self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS"); self.end_headers()
    def do_GET(self):
        b = bot(); self._send(200, {"ok": True, "products": len(b.idx.P), "policy_sections": [s["id"] for s in b.idx.sections]})
    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0)); d = json.loads(self.rfile.read(n) or b"{}")
            msg = str(d.get("message", ""))[:500]; st = d.get("state") if isinstance(d.get("state"), dict) else {}
            self._send(200, bot().ask(msg, st))
        except Exception as e:
            self._send(500, {"reply": "Server error; please retry.", "action": "error", "error": str(e)[:200], "state": {}})
