<div align="center">

# 🛒 SachKart — Grounded Shopping Assistant

**"Jo catalogue mein nahi, wo hum bolte nahi."**
*A Hinglish shopping assistant that never invents a price, a stock status or a policy.*

![Problem](https://img.shields.io/badge/Problem-RT--03-6c5ce7) ![Track](https://img.shields.io/badge/Track-Retail-0a7c5a) ![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab) ![Deps](https://img.shields.io/badge/runtime%20deps-0-brightgreen) ![LLM](https://img.shields.io/badge/LLM-local%20(Ollama%20%7C%20llama.cpp)-orange) ![Hallucinated prices](https://img.shields.io/badge/hallucinated%20prices-0-success)

**Team Archiusx · Bajaj Institute of Technology, Wardha**

</div>

---

## 📌 Overview

| Card | Detail |
|---|---|
| **Problem** | Shoppers ask short, code-mixed questions (*"halka shoes, morning jog ke liye, under 3k"*). A normal chatbot guesses, or makes up prices and policies. |
| **Idea** | Code writes every fact (price, stock, rating, policy) and cites a product ID or policy section. A small **local** LLM may only *parse* hard queries, and its output is validated. |
| **Guarantee** | Every claim is checked by a Python auditor (0 tokens). No proof → the bot asks *which one* or says *we don't have that*. |
| **Inference** | Provided embedding + instruct models, run **locally** via Ollama or llama.cpp. Provider is switched with one env var; the engine never changes. |
| **Dependencies** | Runtime is pure Python stdlib + SQLite FTS5. LLM and dense embeddings are optional. |

## ✨ Feature cards

| 🗣️ Hinglish parser | 🔎 Hybrid retrieval | 🚦 Honest gate | 🧾 Cited answers |
|---|---|---|---|
| Lexicon for *sasta, halka, joote, 2k*, Devanagari, typos | SQLite FTS5 (BM25) + semantic lane + RRF | None → refuse, many → ask, one → answer | `[P123]` / `[POL:returns]` on every claim |

| 🧠 Session memory | 🛡️ Auditor | 🤖 Local LLM (optional) | ⚡ Speed |
|---|---|---|---|
| Slots + shown items in SQLite (*"pehla wala kitne ka hai"*) | Numbers, IDs, words must match the cited row | Fallback parser only, validated, rules-only if it fails | p95 ≈ 10 ms on the no-LLM path |

---

## 🏗️ Architecture

```mermaid
flowchart LR
  subgraph Shopper
    Q["Asks (Hinglish)"]
    R["Reply + proof IDs"]
  end
  subgraph Assistant
    U["Understand<br/>rules + LLM fallback"] --> S["Search<br/>products | policy"]
    S --> M{"Match?"}
    M -- none / off-topic --> RF["Refuse"]
    M -- many --> AK["Ask which one"]
    M -- one / list --> W["Write answer<br/>templates, no LLM"]
    U <--> MEM["Session memory"]
    U -. rules unsure .-> L["Local LLM<br/>Ollama / llama.cpp"]
  end
  subgraph Data
    DB[("index.db<br/>session memory r/w")]
    CAT[("Catalogue + policy<br/>read-only index")]
  end
  subgraph Checker
    A["Check every claim<br/>Python, 0 tokens"]
  end
  Q --> U
  MEM <--> DB
  S --> CAT
  W --> A
  RF --> R
  AK --> R
  A --> R
```

### Request flow (one turn)

```mermaid
sequenceDiagram
  participant UI as Web UI
  participant API as api/chat.py
  participant MEM as Memory (SQLite)
  participant ENG as Engine
  participant LLM as Local LLM (optional)
  participant AUD as Auditor
  UI->>API: POST /api/chat {message, sid}
  API->>MEM: recall(sid) + resolve("pehla wala")
  API->>ENG: ask(query, state)
  ENG->>ENG: parse → retrieve → gate
  opt rules unsure
    ENG->>LLM: JSON slots (max ~90 tokens)
    LLM-->>ENG: slots (validated against catalogue)
  end
  ENG->>AUD: reply + citations
  AUD-->>ENG: ok / fallback to safe reply
  ENG-->>API: reply, action, cited, trace
  API->>MEM: remember(turn)
  API-->>UI: reply + proof IDs + agent steps
```

### Decision gate

| Situation | Action | LLM tokens |
|---|---|---|
| Greeting / thanks / out-of-scope (*track my order*) | Refuse politely | 0 |
| Item not sold (*iPhone*) | Refuse + nearest category | 0 |
| 2+ close matches | Ask which one (name, price, `[ID]`) | 0 |
| Exactly one match | Answer, price + stock copied from data | 0 |
| Policy question | Whole policy section with `[POL:id]` | 0 |
| Rules unsure | One compact LLM parse, validated, then re-run by rules | ≤ ~150 |

---

## 🗄️ Database design

### Entity-relationship diagram

```mermaid
erDiagram
  CATEGORY ||--o{ PRODUCT : contains
  BRAND    ||--o{ PRODUCT : makes
  PRODUCT  ||--o{ PRODUCT_COLOR    : "available in"
  PRODUCT  ||--o{ PRODUCT_SIZE     : "offered in"
  PRODUCT  ||--o{ PRODUCT_MATERIAL : "made of"
  POLICY_SECTION ||--o{ POLICY_LINE : has
  SESSION  ||--o{ TURN : records
  TURN }o--o{ PRODUCT : "shows (IDs)"
  TURN }o--o| POLICY_SECTION : "topic"

  CATEGORY { int category_id PK  string name }
  BRAND    { int brand_id PK  string name }
  PRODUCT {
    string product_id PK
    string title
    string description
    int category_id FK
    int brand_id FK
    real price
    string stock_status
    real rating
    int rating_count
  }
  PRODUCT_COLOR    { string product_id FK  string colour }
  PRODUCT_SIZE     { string product_id FK  string size }
  PRODUCT_MATERIAL { string product_id FK  string material }
  POLICY_SECTION   { string section_id PK  string title }
  POLICY_LINE      { string section_id FK  int line_no  string text }
  SESSION          { string sid PK }
  TURN {
    int id PK
    string sid FK
    real ts
    string query
    string action
    string state
    string shown
    string topic
  }
```

### Relational schemas (logical design)

| Table | Schema | Keys |
|---|---|---|
| **CATEGORY** | `(category_id, name)` | PK `category_id` |
| **BRAND** | `(brand_id, name)` | PK `brand_id` |
| **PRODUCT** | `(product_id, title, description, category_id, brand_id, price, stock_status, rating, rating_count)` | PK `product_id`; FK `category_id`, `brand_id` |
| **PRODUCT_COLOR** | `(product_id, colour)` | PK `(product_id, colour)`; FK `product_id` |
| **PRODUCT_SIZE** | `(product_id, size)` | PK `(product_id, size)`; FK `product_id` |
| **PRODUCT_MATERIAL** | `(product_id, material)` | PK `(product_id, material)`; FK `product_id` |
| **POLICY_SECTION** | `(section_id, title)` | PK `section_id` (`returns`, `exchanges`, `shipping`, `warranty`, `cancellation`) |
| **POLICY_LINE** | `(section_id, line_no, text)` | PK `(section_id, line_no)`; FK `section_id` |
| **TURN** (session memory) | `(id, sid, ts, query, action, state, shown, topic)` | PK `id`; index `i_sid(sid, id)` |

All tables are in 3NF: multi-valued attributes (colours, sizes, materials) are split into their own tables, and category/brand are looked up, not repeated.

### Physical storage (as implemented in SQLite)

`catalogue.json` and `policy.txt` are read-only inputs. At start-up `sachkart/index.py` builds a read-optimised index; `sachkart/memory.py` owns the only writable table.

```sql
-- sachkart/index.py : flattened product table + full-text index (in-memory, rebuilt per warm instance)
CREATE TABLE p (
  i          INTEGER PRIMARY KEY,   -- row id; maps back to product_id (e.g. P5681)
  category   TEXT,
  price      REAL,
  stock      INT,                   -- -1 = unknown
  colors     TEXT, sizes TEXT, materials TEXT
);
CREATE VIRTUAL TABLE f USING fts5(
  title, category, brand, attrs, description,
  tokenize = 'porter unicode61'     -- BM25 lane
);

-- sachkart/memory.py : session memory (data/index.db, falls back to /tmp on Vercel)
CREATE TABLE IF NOT EXISTS turns (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  sid    TEXT,      -- session id
  ts     REAL,      -- unix time (turns older than 7 days are purged)
  query  TEXT,
  action TEXT,      -- answer | list | clarify | refuse | policy
  state  TEXT,      -- JSON slots: categories, max_price, color, material
  shown  TEXT,      -- JSON list of product IDs shown (for "pehla wala")
  topic  TEXT       -- last policy section
);
CREATE INDEX IF NOT EXISTS i_sid ON turns (sid, id);
```

> Memory only supplies **context** (slots, what was just shown). It is never a source of facts.

---

## 🚀 Quick start

```bash
python scripts/make_sample_data.py data   # synthetic data (skip if real files are in data/)
python scripts/chat.py                    # CLI; prefix a query with ? to see the trace
python -m pip install pytest && python -m pytest -q tests
python scripts/run_eval.py                # dev / hold-out eval, latency, naive baseline -> report.md
```

### 🤖 Local LLM + embeddings (provider-independent)

The LLM layer (`sachkart/localllm.py`) talks to any local server. Switch provider with env vars only.

| Provider | Start the model | Environment |
|---|---|---|
| **Ollama** | `ollama run <instruct-model>` | `SACHKART_LLM_PROVIDER=ollama`<br>`SACHKART_LLM_MODEL=<tag>` |
| **llama.cpp** | `llama-server -m model.gguf --port 8080` | `SACHKART_LLM_PROVIDER=llamacpp`<br>`SACHKART_LLM_URL=http://localhost:8080` |
| **Off (default)** | none | leave `SACHKART_LLM_PROVIDER` unset → rules only |

Optional: `SACHKART_LLM_TIMEOUT` (default 8 s), `SACHKART_LLM_NARRATE=1` (one lead-in sentence, lexically fenced).
Dense lane with the provided embedder: `SACHKART_EMBED=<model path>` (needs `sentence-transformers`, `numpy`), then recalibrate `COS_THR` on the DEV split only.

If the model is down, slow or returns bad JSON, SachKart silently falls back to the deterministic reply.

---

## 📁 Project layout

| Path | Role |
|---|---|
| `sachkart/adapter.py` | Schema + citation format (the one file to edit for the real data) |
| `sachkart/index.py` | SQLite FTS5 + sparse/dense retrieval, RRF |
| `sachkart/parse.py`, `lexicon.py`, `textutil.py`, `nlp.py` | Hinglish query parser |
| `sachkart/engine.py` | Gate: refuse / ask / answer |
| `sachkart/compose.py` | Template answers (all facts copied from data) |
| `sachkart/audit.py` | Claim checker, 0 tokens |
| `sachkart/memory.py` | Session memory |
| `sachkart/localllm.py` | Local LLM client (Ollama / llama.cpp) + validators |
| `sachkart/embed.py`, `llm.py` | Optional dense lane / direct GGUF hook |
| `api/chat.py`, `public/index.html` | Vercel function + chat UI |
| `tests/`, `scripts/` | 28+ tests, eval harness, sample-data generator |

## 🧪 Evaluation (synthetic data, self-made tests; smoke-test level)

| Metric | Result |
|---|---|
| Action / refusal accuracy (dev / hold-out) | 100% / 100% (272 cases) |
| Hallucinated prices | **0** |
| Latency p50 / p95 (no-LLM path) | ≈ 3 ms / ≈ 10 ms |
| LLM tokens on ask / refuse / policy | 0 |
| Naive top-1 RAG baseline | ≈ 61% |

These come from our own test set, so treat them as a smoke test; the real catalogue and evaluator are the true check.

## ☁️ Deploy (Vercel)

Push to GitHub → Import in Vercel (framework *Other*, output dir `public`). Check `GET /api/chat` for health, then open the UI. The function needs no `requirements`. The LLM is optional there; hosted functions can't reach a local Ollama, so Vercel runs the rules-only path.

## 🔖 Citation format

Default `[P123]` for products and `[POL:returns]` for policy. Change it only in `sachkart/config.py` after reading the real `evaluate.py`.

## ⚠️ Known limits

Citation format is a guess until the real evaluator is seen · dense lane and LLM are untested without the provided models · Devanagari map is small · curated absent-item hints must be edited for the real catalogue.

---
<div align="center">Built by <b>Team Archiusx</b> · BIT Wardha · Hackathon problem RT-03</div>
