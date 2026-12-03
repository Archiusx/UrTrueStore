"""Optional LLM hooks (OFF by default: SACHKART_LLM=1 + SACHKART_GGUF=/path/model.gguf, needs llama-cpp-python).
Used for (1) fallback parse when search finds little, (2) a short extractive note. Output is always validated; failure -> None."""
import json, os, re
_llm = None
def _get():
    global _llm
    if _llm is None:
        from llama_cpp import Llama
        _llm = Llama(model_path=os.environ["SACHKART_GGUF"], n_ctx=2048, verbose=False)
    return _llm
def _finish(raw):
    raw = "{" + raw
    if raw.count("{") > raw.count("}"):
        raw = re.sub(r',?\s*"[^"]*$', "", raw).rstrip(",") + "]" * (raw.count("[") - raw.count("]")) + "}"
    return json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
def _run(prompt, max_tokens):
    out = _get()(prompt, max_tokens=max_tokens, temperature=0)
    return out["choices"][0]["text"], out.get("usage", {}).get("total_tokens", 0)
def parse_fallback(query, max_tokens=150):
    try:
        raw, tok = _run(f'Query: {query}\nReturn JSON keys category,max_price,color,soft_terms only.\n{{', max_tokens)
        d = _finish(raw); return {k: d[k] for k in ("category", "max_price", "color", "soft_terms") if k in d}, tok
    except Exception: return {}, 0
def note(desc, max_tokens=80):
    try:
        d = re.sub(r"<[^>]+>|[{}\[\]]", " ", desc)[:300]
        raw, tok = _run(f'Description: {d}\nReturn JSON with key bullets (max 2, copy words from the description).\n{{', max_tokens)
        return _finish(raw).get("bullets", []), tok
    except Exception: return [], 0
