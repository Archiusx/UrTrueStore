# Requirements (derived from RT-03 + our design decisions)

## Functional
| ID | Requirement | Status |
|---|---|---|
| F1 | Chat over catalogue: CLI (`scripts/chat.py`), web (`public/index.html` + `api/chat.py`) | done |
| F2 | Every factual claim cites `[product_id]` or `[POL:section]`; format in ONE place (`config.CITE_*`, `adapter.format_citation`) | done; verify vs real evaluate.py |
| F3 | Price/stock/rating/policy text copied from data by code, never LLM-written | done |
| F4 | Refuse out-of-catalogue (iPhone), refuse scope-out (orders/account/payment/coupon) | done |
| F5 | Clarify (never guess) on trap: singular price/stock/rating ask with 2+ matches, list top 4 with prices+IDs | done |
| F6 | Hinglish/code-mixed: lexicon, filler stop-words, 2k/Rs 2,000/hazar parsing, typo tolerance, Devanagari (small map) | done (extend map on real data) |
| F7 | Hard filters (budget, colour, size, material, stock, category) vs soft needs (rank only, evidence note) | done |
| F8 | Filter relaxation one-at-a-time, always disclosed | done |
| F9 | Policy: whole sections, verbatim; independent of product gate; mixed = policy first | done |
| F10 | Multi-turn memory: carry budget/material/colour; CLEAR ("any color", "no budget"); category change resets slots | done |
| F11 | Auditor (pure Python): citations exist, every number/price traceable, failing reply replaced | done |
| F12 | Optional LLM (OFF by default): fallback parse + extractive note, validated | hook only, untested (no model here) |
| F13 | Provided embedder as dense lane | `embed.py` written (SACHKART_EMBED), untested without model; sparse n-gram lane is default |

## Non-functional
- Latency: p95 < 1 s on no-LLM path (measured ~8 ms on 5k synthetic rows). LLM path must be timed separately.
- Tokens: 0 on all non-LLM paths; LLM max 150 tokens/call.
- Offline, zero third-party runtime deps (stdlib + sqlite3 FTS5) so it deploys on Vercel.
- Reproducible eval: seeded, 70/30 dev/hold-out, never tune on hold-out.
- Targets are PRE-EVAL on synthetic data until run on the real catalogue + evaluate.py.

## Hour-0 tasks on real data
1. Read evaluate.py: exact citation regex + I/O schema -> edit `sachkart/config.py` (CITE_*) and `adapter.py`.
2. Inspect real catalogue columns/dirty values -> edit `adapter.ALIASES`, `textutil.COLORS`, `adapter.MATERIALS`, `lexicon.CATEGORY_WORDS`.
3. Replace `data/catalogue.json` + `data/policy.txt`; run `pytest`, `python scripts/run_eval.py`.
4. Calibrate `config.COS_THR` and `MARGIN` on DEV only.
