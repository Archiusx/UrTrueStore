# SachKart: grounded shopping assistant (RT-03)
"Jo catalogue mein nahi, wo hum bolte nahi." Read PROBLEM_STATEMENT.md, REQUIREMENTS.md, PROGRESS.md, SOLUTION.md first.

## Run
```
python scripts/make_sample_data.py data     # synthetic data (skip if real files placed in data/)
python scripts/chat.py                       # CLI; prefix a query with ? for trace
python -m pytest -q tests                    # 28 tests (12 core + 16 adversarial)
python scripts/run_eval.py                   # dev/hold-out + latency + naive baseline; also writes report.md
```
## Layout
`sachkart/`: adapter (schema+citation, Hour-0 file), config, textutil, lexicon, index (FTS5+sparse), parse, policy, engine (gate), compose (templates), audit, llm (optional).
`api/chat.py` Vercel function; `public/index.html` chat UI; `docs/` deck, diagrams, archive.
## Deploy (Vercel)
Push repo to GitHub -> vercel.com "Import Project" (framework: Other, no build command; output dir `public` from vercel.json). Test: `GET /api/chat` health, then the UI. Python runtime needs no requirements. `.vercelignore` keeps docs/tests out of the function bundle. If the function cannot find data, check `includeFiles` in vercel.json.
## Optional dense lane / LLM (both OFF by default, untested without the provided models)
`SACHKART_EMBED=<provided embedder path>` (needs sentence-transformers + numpy) -> `sachkart/embed.py`; then recalibrate `COS_THR` on DEV. `SACHKART_LLM=1 SACHKART_GGUF=<model.gguf>` -> `llm.py`.
## Citation format
Default `[P123]` / `[POL:returns]`. Change only `sachkart/config.py` after reading the real evaluate.py.
