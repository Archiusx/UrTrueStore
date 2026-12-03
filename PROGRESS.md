# PROGRESS (as of 2026-12-03, ~90% of Round-1 + engine done)

## Update (3 Dec, second pass on code only; slides/diagrams untouched)
Probed with ~50 adversarial queries; fixed: typos ("sneekers", "runing") via vocab fuzzy-correct (curated absent list protects "speaker" != "sneaker"); Devanagari Hindi (transliteration map in `textutil.DEVA`); direct product-ID lookup ("price of P5681", unknown ID refused; this used to fail the audit); "laptops" no longer answered with Laptop Backpacks (absent word as mere modifier); negated material ("not cotton") now EXCLUDES; vague "kuch sasta dikhao" asks category instead of refusing; "under 10" no longer silently ignored; filler words (bechte, milta...). New: `sachkart/embed.py` (dense lane, untested), `report.md` written by run_eval, `.vercelignore`, `tests/test_adversarial.py` (23 tests pass). Eval unchanged: 272 cases, 0 failures, 0 hallucinated prices, p95 ~10 ms (still synthetic data).
Third pass: "not under 5000" now means >= 5000; "out of stock X" filter; "which categories" answered; two policy topics in one question both shown; Hindi number words (teen sau, do hazaar, तीन सौ); 28 tests pass.
Still open: real catalogue + real evaluate.py (citation format is a guess), dense lane/LLM untested, Devanagari map is small, curated ABSENT_HINTS must be edited for the real catalogue.

## Done
- Round-1 deck reviewed + fixed (`docs/deck/SachKart_Round1_updated.pptx`); swimlane diagrams (`docs/*.png`, svg sources).
- Full engine in `sachkart/` (parse -> retrieve -> gate -> compose -> audit), SQLite FTS5 + sparse n-gram semantic lane + RRF.
- Synthetic 5,000-product catalogue + policy (`scripts/make_sample_data.py`, `data/`), incl. 3 blue running-shoe trap + dirty rows.
- Eval harness (`scripts/evalset.py`, `scripts/run_eval.py`): 272 cases, independent scorer, naive top-1 baseline.
- 23 pytest tests pass. Vercel files: `api/chat.py`, `public/index.html`, `vercel.json`.

## Measured (synthetic data, self-made tests; NOT real scores)
SachKart: action/refusal acc 100% dev / 100% hold-out, hallucinated prices 0, p50 ~3 ms, p95 ~8 ms, 0 LLM tokens.
Naive top-1 baseline: ~61% action acc, 0% on trap/ooc/policy/scope. WARNING: 100% is suspicious (tests written by the same author as the code; we fixed 4 real failures found by the first run). Treat as smoke test; harder adversarial queries are needed.

## Bugs found and fixed so far
exact-title tie (longest title wins); brand-not-stocked ("Puma sneakers") now refuses + nearest; "headphones ki warranty" = policy only; "no budget limit" no longer refuses; relaxation drops the filter that actually causes 0 hits; price audit false positive on "₹999."; deck latency claim.

## NOT done / next (priority order)
1. Run on REAL catalogue + REAL evaluate.py (Hour 0 list in REQUIREMENTS.md). Citation format is a guess.
2. Deploy to Vercel (see README) and test `/api/chat`; cold start builds index ~0.7 s.
3. Provided embedder as dense lane + calibrate COS_THR; provided instruct model via `llm.py` (SACHKART_LLM=1, SACHKART_GGUF) + ablation. Both untested here.
4. Adversarial eval set (typos, Devanagari Hindi, "under 2k and cotton and size M", negations, brand+category mixes, 'jute' material vs joote).
5. Token/latency report as file (run_eval prints it; save to report.md).
6. Deck: fill Team ID/name/college (slide 1), GitHub link (slide 4); update numbers only with real-run results; slide 3 now says "Vercel web UI".
7. Known weak spots: unknown non-brand tokens with a matched category only add a note; Devanagari input; stock "Limited" treated as in stock; list totals come from RRF-matched union not full category size.

## Decisions (why)
Code writes facts, LLM optional; margin gate replaced by trap rule for singular asks; no exact-noun refusal (typos), vocab+fuzzy+curated absent list instead; Vercel => stateless API, client holds session state, zero deps; Streamlit dropped (can't run on Vercel).
