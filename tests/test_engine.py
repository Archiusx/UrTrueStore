import sys, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from sachkart.engine import SachKart
from sachkart.adapter import citation_regexes, format_citation
from sachkart.parse import update_state, CLEAR
from sachkart.audit import audit, note_ok
D = Path(__file__).resolve().parent.parent / "data"
@pytest.fixture(scope="module")
def bot(): return SachKart.from_files(D / "catalogue.json", D / "policy.txt")

def test_citation_roundtrip():   # Hour 0: also feed a sample reply to the REAL evaluate.py
    rp, rs = citation_regexes(); assert rp.search(format_citation("P", "P123")).group("id") == "P123"; assert rs.search(format_citation("POL", "returns")).group("id") == "returns"

def test_trap_asks(bot):
    r = bot.ask("what's the price of the blue running shoe?"); assert r["action"] == "clarify" and len(r["cited"]["products"]) >= 2

def test_ooc_refuses(bot):
    for q in ["do you sell iPhones?", "MacBook Air", "Puma sneakers", "PlayStation 5"]: assert bot.ask(q)["action"] == "refuse", q

def test_scope_out(bot):
    assert bot.ask("track my order")["action"] == "refuse"

def test_policy_verbatim(bot):
    r = bot.ask("return policy kya hai"); assert r["action"] == "policy" and "7 days" in r["reply"] and r["cited"]["sections"] == ["returns"]

def test_mixed_has_both(bot):
    r = bot.ask("cotton shirts under 1500, can I return them?"); assert r["action"] == "both" and r["cited"]["sections"] and r["cited"]["products"]
    assert r["reply"].index("Policy") < r["reply"].index("Yeh options")      # policy first

def test_prices_match_catalogue(bot):
    r = bot.ask("Show me running shoes under 2000")
    for i in r["cited"]["products"]: assert bot.idx.by_id[i]["price"] <= 2000

def test_multiturn_and_clear(bot):
    st = {}
    for q in ["running shoes", "under 2000", "blue"]: st = bot.ask(q, st)["state"]
    assert st["max_price"] == 2000 and st["color"] == "blue"
    st = bot.ask("actually any color", st)["state"]; assert "color" not in st
    st = bot.ask("no budget limit", st)["state"]; assert "max_price" not in st
    st = bot.ask("cotton shirts", st)["state"]; assert "color" not in st      # category change resets category slots

def test_update_state_clear():
    assert "max_price" not in update_state({"max_price": 2000}, {"max_price": CLEAR}, [])

def test_auditor_blocks_wrong_price(bot):
    pid = bot.idx.P[0]["id"]; wrong = f"X costs ₹1 {format_citation('P', pid)}"
    ok, probs = audit(wrong, bot.idx.by_id, bot.idx.sec_by_id); assert not ok

def test_note_extractive():
    d = "Water resistant up to 30m, not suitable for swimming."
    assert note_ok("not suitable for swimming", d) and not note_ok("suitable for swimming", d) and not note_ok("water resistant up to 50m", d)

def test_filler_and_hinglish(bot):
    r = bot.ask("bhai 1500 tak koi mast waterproof ghadi dikha do"); assert r["action"] in ("list", "answer") and r["cited"]["products"]
    assert all(bot.idx.by_id[i]["price"] <= 1500 and bot.idx.by_id[i]["category"] == "Watches" for i in r["cited"]["products"])


def test_chitchat_not_treated_as_product():
    from sachkart.engine import SachKart
    b = SachKart.from_files("data/catalogue.json", "data/policy.txt")
    r = b.ask("Tu kya krega ?"); assert r["action"] == "greeting" and "hamare catalogue mein nahi" not in r["reply"]


def test_used_item_followup_is_returns_policy():
    from sachkart.engine import SachKart
    b = SachKart.from_files("data/catalogue.json", "data/policy.txt")
    r = b.ask("Use toh kar liya hai ?"); assert r["action"] == "policy" and "[POL:returns]" in r["reply"]


def test_budget_only_asks_category():
    from sachkart.engine import SachKart
    b = SachKart.from_files("data/catalogue.json", "data/policy.txt")
    r = b.ask("400 rs ki range me dikha"); assert r["action"] == "clarify" and r["state"].get("max_price") == 400


def test_memory_resolves_ordinal(tmp_path, monkeypatch):
    import json
    monkeypatch.setenv("SACHKART_DB", str(tmp_path / "index.db"))
    from sachkart import memory; memory._conn = None
    from api.chat import answer
    c, a = answer(json.dumps({"message": "black shoes dikha", "sid": "s1"}).encode())
    c, b = answer(json.dumps({"message": "pehla wala kitne ka hai", "sid": "s1"}).encode())
    assert b["trace"]["memory"]["resolved"] == a["cited"]["products"][0] and b["action"] == "answer" and b["steps"][0].startswith("Retrieving memory")
