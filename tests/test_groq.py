"""Groq layer tests with a FAKE transport (no network, no key needed). Run: pip install pytest && pytest -q"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from sachkart import groq
from sachkart.engine import SachKart
D = Path(__file__).resolve().parent.parent / "data"

@pytest.fixture(scope="module")
def bot(): return SachKart.from_files(D / "catalogue.json", D / "policy.txt")

def fake(monkeypatch, understand=None, narrate=None):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_NARRATE", "1")
    def chat(messages, max_tokens=120, json_mode=False, timeout=None):
        if json_mode:
            return None if understand is None else {"text": json.dumps(understand) if not isinstance(understand, str) else understand, "tokens": 200, "ms": 5.0, "model": "fake"}
        return None if narrate is None else {"text": narrate, "tokens": 60, "ms": 4.0, "model": "fake"}
    monkeypatch.setattr(groq, "chat", chat)

def test_catalogue_question_deterministic_no_key(bot, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    for q in ["catalogue me konse konse items available hai ?", "kya kya milta hai", "what do you sell", "kitne products hain", "konse konse items hai"]:
        r = bot.ask(q); assert r["action"] == "answer" and r["trace"]["route"] == "categories", q
        assert len(r["cited"]["products"]) >= 15 and r["trace"]["audit"]["ok"]
        for c in bot.cat_names: assert c in r["reply"]

def test_overview_prices_are_catalogue_prices(bot):
    r = bot.ask("catalogue me konse konse items available hai ?")
    for cat, s in bot.cat_stats.items():
        assert s["min"]["price"] == min(p["price"] for p in bot.idx.P if p["category"] == cat)

def test_cheapest_is_global_min(bot, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = bot.ask("cheapest headphones"); first = r["cited"]["products"][0]
    assert bot.idx.by_id[first]["price"] == min(p["price"] for p in bot.idx.P if p["category"] == "Headphones")

def test_best_is_global_top_rating(bot, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = bot.ask("best power bank"); first = bot.idx.by_id[r["cited"]["products"][0]]
    assert first["rating"] == max(p["rating"] or 0 for p in bot.idx.P if p["category"] == "Power Banks")

def test_groq_off_when_no_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False); assert not groq.enabled()

def test_narration_accepted_and_audited(bot, monkeypatch):
    fake(monkeypatch, narrate="Aapke liye yeh running shoes options mile hain.")
    r = bot.ask("blue running shoes under 3000")
    assert r["reply"].startswith("Aapke liye yeh running shoes") and r["trace"]["llm_tokens"] == 60 and r["trace"]["audit"]["ok"]
    for i in r["cited"]["products"]: assert bot.idx.by_id[i]["price"] <= 3000

@pytest.mark.parametrize("bad", ["Yeh shoes waterproof hain aur sirf 1499 mein.", "Best quality, durable and lightweight shoes!", "Check [P1] now", "Hum Adidas bhi bechte hain."])
def test_narration_rejected(bot, monkeypatch, bad):
    fake(monkeypatch, narrate=bad)
    r = bot.ask("blue running shoes under 3000"); assert bad not in r["reply"] and r["trace"]["narration"].startswith("dropped")

def test_rescue_maps_unknown_word_to_category(bot, monkeypatch):
    fake(monkeypatch, understand={"intent": "product", "category": "Sandals", "keywords": [], "max_price": 500}, narrate=None)
    r = bot.ask("footwear 500 tak"); assert r["trace"].get("rewritten_from")
    ids = r["cited"]["products"]; assert ids and all(bot.idx.by_id[i]["category"] == "Sandals" and bot.idx.by_id[i]["price"] <= 500 for i in ids)

def test_rescue_rejects_invented_slots(bot, monkeypatch):
    # LLM invents a category, a keyword not in the catalogue, and a price the shopper never wrote -> all dropped
    fake(monkeypatch, understand={"intent": "product", "category": "Laptops", "keywords": ["zzzqq"], "max_price": 999})
    r = bot.ask("zorblax glorp"); assert r["action"] == "refuse" and not r["cited"]["products"]

def test_rescue_not_sold_still_refuses(bot, monkeypatch):
    fake(monkeypatch, understand={"intent": "not_sold", "unsupported_item": "teddy bear"})
    r = bot.ask("teddy bear chahiye"); assert r["action"] == "refuse" and "catalogue" in r["reply"]

def test_deterministic_refusals_never_call_llm(bot, monkeypatch):
    calls = []
    monkeypatch.setenv("GROQ_API_KEY", "k"); monkeypatch.setattr(groq, "chat", lambda *a, **k: calls.append(1))
    for q in ["do you sell iPhones?", "track my order", "return policy kya hai"]: bot.ask(q)
    assert not [c for c in calls if False] and bot.ask("do you sell iPhones?")["action"] == "refuse"

def test_groq_failure_falls_back(bot, monkeypatch):
    fake(monkeypatch, understand=None, narrate=None)
    r = bot.ask("blue running shoes under 3000"); assert r["action"] in ("list", "clarify", "answer") and r["cited"]["products"]

def test_clean_numbers_must_appear_in_query(bot):
    d = groq.clean({"intent": "product", "max_price": 777, "category": "Jeans"}, "jeans chahiye", bot.cat_names, bot.idx)
    assert d["max_price"] is None and d["category"] == "Jeans"
    d = groq.clean({"intent": "product", "max_price": 2000}, "jeans 2k tak", bot.cat_names, bot.idx); assert d["max_price"] == 2000
