> **Status note (Dec 3):** implemented in `sachkart/`; see PROGRESS.md. Changes since this plan: Streamlit replaced by Vercel web UI (static page + `api/chat.py`); entity_gate replaced by vocab+fuzzy+curated-absent list; 'Ask' only for singular asks, discovery queries list top 4; embedder = sparse char-ngram lane (dense hook pending); LLM is optional/off. `docs/archive/sachkart_core.py` is the superseded snippet file.

# SachKart: The Shopping Assistant That Doesn't Lie (RT-03, Retail)

Tagline: "Jo catalogue mein nahi, wo hum bolte nahi."

## 1. Problem (from RT-03)
- Retail chatbots invent products, prices and return policies. A wrong price is a legal and trust problem (Air Canada chatbot case).
- Given: 5,000-product catalogue (title, description, attributes, price, stock, category, ratings), policy text, 150 hidden test questions (answerable, ambiguous, out-of-catalogue, trap), small embedding model + small instruct model (offline).
- Constraints: catalogue is the only truth; shoppers write short, code-mixed (Hinglish) queries; no user account or orders.
- Deliverables: working chat (CLI/notebook/web), citation on every claim (product ID or policy section), clarify/refuse path, evaluate.py score (groundedness, helpfulness, refusal accuracy, heavy penalty for hallucinated prices), latency + token report. Stretch: multi-turn budget ("under 2000, and I want cotton").

## 2. Solution in 3 lines
SachKart answers only from the catalogue and policy text. Code copies price, stock and policy sections straight from the data with IDs; a small local LLM is used only as a parse fallback and an optional short description note (flag, off by default), and a Python checker verifies it. If proof is missing it asks which one or refuses, never guesses.

## 3. Architecture (swimlane: Shopper, Assistant, Data, Checker)
1. **Shopper** asks a question (Hinglish, any wording).
2. **Understand** (Assistant): rules + Hinglish word list first (2k, Rs 2,000, sasta, joote = shoes). Split **hard filters** (budget, colour, size, stock, category) from **soft needs** (light, monsoon, comfortable) that only rank, never refuse. Route: product, policy, or both (mixed questions). Small LLM runs only if search finds little (no category matched or fewer than 2 hits); output is a fixed flat JSON schema, validated, max 150 tokens, fallback to plain search on parse failure.
3. **Session memory**: carries budget, material, size across turns. Resets category-specific slots when the product category changes; carries them for follow-ups like "under 2k?".
4. **Search**: hard filters in SQLite, then BM25 (FTS5) + embeddings fused by RRF over products; policy searched as whole sections. Policy and product paths run in parallel.
5. **Database (SQLite)**: products, policy sections, cached vectors. Read-only at query time.
6. **Matches? gateway (3 outcomes)**:
   - None -> **Refuse** template ("catalogue mein nahi hai") plus nearest items. No LLM.
   - Many (top-1 vs top-2 score gap small) -> **Ask which one** template listing options with prices and IDs. No LLM.
   - One clear -> **Write answer**.
7. **Write answer**: price, stock, rating, policy copied from data with IDs; LLM adds only a short note from the description.
8. **Check every claim** (Python, 0 tokens): numbers, IDs, attribute words must match the cited row; LLM bullets must be extractive (rapidfuzz partial_ratio >= 80 vs description, negation check). Fail -> drop that note and show the original description snippet; facts stay intact.
9. Shopper gets reply with facts + proof IDs. Ask/Refuse replies exit early and skip answer generation.

## 4. Key decisions
| Decision | Rejected | Why |
|---|---|---|
| Code writes facts, LLM only summarises | LLM writes all | wrong price must be impossible, not unlikely |
| Margin-based gate (top-1 vs top-2 + coverage) | fixed raw score cutoff | raw BM25/cosine scores shift with query length |
| RRF fusion | adding BM25 and cosine directly | FTS5 BM25 is negative and unbounded |
| Soft needs rank, never refuse | treat as filters | "light" must not block valid products |
| Whole policy sections cited | single sentences | exceptions often sit in the next sentence |
| LLM only as fallback | LLM on every query | token and latency budget |
| Ask when ties exist | pick best match | guessing is how wrong prices get quoted |

## 5. Hinglish and vague queries
- Hand-write only a category/need lexicon (about 20-40 words): joote/jute -> shoes, kapde -> clothing, ghadi -> watch, chappal -> sandals, sasta -> low price. Check the catalogue `category` column first.
- Need-expansion map for BM25 query only: monsoon -> waterproof/rubber; summer -> cotton/breathable; jog -> running/lightweight; halka -> lightweight.
- If a need has no evidence in descriptions, say so ("waterproof not mentioned") and show nearest options; do not refuse.
- Ambiguous words (jute = material vs joote = shoes): lexicon before fuzzy match, bias to shoes when "size" is present.

## 6. Code snippets to start from
```python
# safe LLM parse with fixed schema + fallback
def safe_parse(raw, query):
    try:
        raw = re.sub(r"```(?:json)?", "", raw).strip()
        d = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
        d = {k: d[k] for k in ("intent","max_price","color","soft_terms") if k in d}
        if d.get("intent") not in {"product","policy"}: d["intent"] = "product"
        return d
    except Exception:
        return {"intent": "product", "soft_terms": query}

def needs_llm(parsed, hits):
    return parsed.get("category") is None or len(hits) < 2

def rrf(bm25_ids, emb_ids, k=60):
    s = {}
    for ids in (bm25_ids, emb_ids):
        for r, pid in enumerate(ids): s[pid] = s.get(pid, 0) + 1/(k+r+1)
    return sorted(s.items(), key=lambda x: -x[1])

CLEAR = object()   # parser emits CLEAR for "no budget limit", "any color", "forget cotton"
def update_state(state, new):
    if new.get("category") and new["category"] != state.get("category"): state = {}
    out = dict(state)
    for k, v in new.items():
        if v is CLEAR: out.pop(k, None)      # explicit clear works
        elif v: out[k] = v                   # new value overrides old (cotton -> polyester)
    return out

def must_clarify(parsed, hits):
    """Trap gate: a specific factual ask (price/stock) with 2+ filtered hits never
    uses the score margin. Ask, listing up to 5 with price and ID."""
    specific = parsed.get("ask") in {"price", "stock", "rating"} and not parsed.get("product_id")
    return specific and len(hits) > 1

STOP = {"bhai","koi","mast","dikha","do","batao","hota","hai","kitne","din","mein","yaar","please","na"}
def clean(tokens): return [t for t in tokens if t not in STOP]   # before BM25 and entity check

# entity_gate REMOVED: exact-noun refusal false-refuses typos/synonyms (addidas, sneakers). See sachkart_core.py: no_support().

NEG = re.compile(r"\b(not|no|without|nahi)\b")
def bullet_ok(b, row):
    if not set(re.findall(r"\d+", b)) <= row.numbers: return False
    if bool(NEG.search(b)) != bool(NEG.search(row.description.lower())): return False
    return fuzz.partial_ratio(b.lower(), row.description.lower()) >= 80
```

## 7. Evaluation plan
- Build `evalset.py`: 300+ labelled queries (scripted from catalogue + 40-50 hand-written tricky ones), split 70/30 with a fixed seed. Never tune on the 30% hold-out.
- Categories: answerable, trap (3 blue running shoes), out-of-catalogue (iPhone), scope-out (order tracking), policy, mixed product+policy, Hinglish noisy, vague ("halka, morning jog"), multi-turn.
- Compare: naive RAG with provided instruct model vs SachKart (LLM off) vs with fallback parse vs with description note. Show trade-off chart: refusal rate vs hallucination rate.
- Report p50/p95 latency per path (no-LLM, fallback parse, note), LLM tokens in/out per query, embedding calls; save as `report.md` from `run_eval.py` (deliverable 5).
- Score the same way evaluate.py will: groundedness, helpfulness, refusal accuracy, hallucinated-price penalty. Add a rule: any price in a reply not equal to a catalogue price = hard fail in CI.

## 8. Targets (measure, then update slides honestly)
| Metric | Target |
|---|---|
| Hallucinated prices | 0 |
| Refusal and clarify accuracy | above naive RAG on hold-out |
| Policy, vague, multi-turn queries | 85%+ |
| Latency p95 | under 1 s on the no-LLM path (most queries); LLM path timed and reported separately, never claimed under 2 s unless measured on the target CPU |
| LLM tokens | 0 on ask, refuse, policy; max 150 when used |
| Provided evaluate.py | run on day 1, then after every change |

## 8b. Gaps closed after judge review (map to RT-03 text)
- **Scope-out is explicit**: no user account, order history, payment -> "order tracking", "meri return request" get a fixed refusal template that points to policy only.
- **Snapshot honesty**: every price/stock line ends with "as of catalogue snapshot"; never say "live" or "today".
- **Trap questions** ("price of blue running shoe", 3 exist): list all with price+ID and ask which; never pick one.
- **Out-of-catalogue** ("iPhone"): refuse, show nearest category only if it clearly exists. Brand/entity check: query nouns with no catalogue hit -> refuse, no semantic near-miss answer.
- **Ambiguous**: ask one disambiguating question (colour, size, budget), max 3 options.
- **Citation format**: `[P:<product_id>]`, `[POL:<section>]`; confirm exact format from evaluate.py in `adapter.py`.
- **Prompt injection**: descriptions are data, never instructions; strip imperative text before the LLM sees it.
- **Normalisation**: Rs, Rs., INR, 2k, 2,000, 2000/- all parse to one number; Devanagari and Roman Hinglish both mapped in the lexicon.
- **Latency honesty**: LLM path cached by query hash; model loaded once at start; embeddings of the query only (catalogue vectors precomputed).

## 8c. Second review fixes
- LLM note is **OFF by default**; turn on only if the ablation on evaluate.py shows a helpfulness gain with no groundedness loss. Policy answers are always verbatim sections (a fuzzy check cannot catch "no returns on innerwear" flipped to "free returns").
- Trap gate uses `must_clarify` (above), not score margin. Out-of-scope (orders, account) routes Understand -> Refuse directly, no DB lookup.
- Refusal is hybrid: BM25 hits = 0 AND top cosine < threshold (calibrated on dev), plus a short curated absent-brand list with fuzzy match. Never exact-noun on general words. Filler words are stripped first so they never trigger false refusals.
- `update_state` bug fixed: CLEAR sentinel lets "no budget limit" / "any color" remove a slot.
- Slide numbers are labelled targets (pre-eval); replace with measured values after the real run.

## 8d. Round-2 engineering fixes (all in `sachkart_core.py`, self-tested)
1. **Hybrid no-hit refusal** replaces entity_gate; calibrate cosine threshold on dev ("iphone" vs "sneakers").
2. **Ingest normalisation** of colour (Navy/#000080 -> blue), size (UK 8 -> 8), stock, price at ingest; **filter relaxation** one at a time (size, colour, then budget) with a disclosed note.
3. **Clarify only on singular asks** ("price of the blue running shoe"); discovery ("show running shoes under 2000") lists top 3-4; clarify text names what differs.
4. **Mixed routing**: policy block is built independently and goes first; product gate cannot suppress it.
5. **Citation**: single `format_citation()`; Hour 0: feed 3 mock replies to evaluate.py and assert 100% IDs parsed.
6. **LLM guards**: strip tags/JSON noise, 300-char description cap, prefill `{`, repair truncated JSON, fallback to raw description.
Hour 0 order: evaluate.py regex -> inspect dirty colour/size/stock -> ingest.py -> threshold calibration.

## 9. Risks and honest limits
- Hidden questions may be worded differently from our tests: keep hold-out, review failures by pattern, every LLM step has a fallback so we are never worse than plain search.
- Free-text summaries are hard to verify (fuzzy check can miss subtle meaning errors, negation is only partly covered); low overlap shows the raw description.
- Our test set is self-made, so hold-out scores may look better than the real test.
- Size or attributes may exist only in free text; if so, say size cannot be confirmed and show what is written.
- Hour 0 on real data: read evaluate.py for the exact citation format and catalogue schema; wrap them in `adapter.py`.

## 10. Round 1 submission checklist
- File: `SachKart_Round1.pptx` (4 slides, template format kept).
- Fill yourself: Team ID, Team Name, College (slide 1), GitHub link (slide 4), architecture diagram image in slide 3 dashed box.
- Diagram: use the latest swimlane (Shopper, Assistant, Data, Checker, 3-way gateway, session memory, SQLite + vectors).
- Optional wording tweak on slide 2 Retriever: "Product path: filters + BM25 + embeddings. Policy path: policy sections."

## 11. Suggested module layout
adapter.py, ingest.py, parse.py (lexicon + LLM fallback), retrieve.py (filters, FTS5, embeddings, RRF), gate.py (none/many/one), compose.py (templates + citations), audit.py, chat.py (CLI + session memory + trace), evalset.py, run_eval.py, api/chat.py + public/index.html.

## 12. Build order
1. Ingest + search + templates + citations + refuse/clarify (CLI).
2. Policy sections path and mixed routing.
3. Session memory and relaxation notes.
4. Eval harness + naive RAG baseline, tune margin on dev only.
5. LLM fallback parse and description note behind flags, then ablation.
6. Vercel web UI with trace ("why this answer"), then slides numbers update.
