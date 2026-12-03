"""python scripts/run_eval.py [--catalogue data/catalogue.json --policy data/policy.txt]
Independent scorer (re-reads catalogue; does not reuse the engine's auditor). Reports dev vs hold-out, latency, tokens, naive baseline."""
import argparse, contextlib, io, json, re, statistics, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from sachkart.engine import SachKart
from sachkart.adapter import citation_regexes, format_citation
from sachkart.textutil import fmt_price
import evalset

NUM = re.compile(r"\d[\d,]*\.?\d*")
def prices_in(text): return {float(m.replace(",", "").rstrip(".")) for m in re.findall(r"₹\s*(\d[\d,]*\.?\d*)", text)}

def score(bot, case, res_list):
    ix = bot.idx; rp, rs = citation_regexes(); last = res_list[-1]; reply = last["reply"]; e = case["expect"]; out = {}
    pids = [m.group("id") for m in rp.finditer(reply)]; sids = [m.group("id") for m in rs.finditer(reply)]
    valid = all(i in ix.by_id for i in pids if not i.startswith("POL:")) and all(s in ix.sec_by_id for s in sids)
    allowed = {ix.by_id[i]["price"] for i in pids if i in ix.by_id}
    q_nums = {float(x.replace(",", "")) for t in case["turns"] for x in NUM.findall(t.replace("k", "000")) if x.replace(",", "").replace(".", "").isdigit()}
    sec_nums = {float(x.replace(",", "").rstrip(".")) for s in sids if s in ix.sec_by_id for x in NUM.findall(ix.sec_by_id[s]["text"]) if x.replace(",", "").rstrip(".")}
    halluc = [p for p in prices_in(reply) if p not in allowed and p not in q_nums and p not in sec_nums]
    out["halluc"] = bool(halluc); out["grounded"] = valid and not halluc
    out["action_ok"] = last["action"] in e["actions"]
    if "pid" in e: out["price_ok"] = e["pid"] in pids and e["price"] in prices_in(reply)
    if case["kind"] == "trap": out["trap_ok"] = last["action"] == "clarify" and len(set(pids)) >= e["min_ids"]
    if "section" in e: out["section_ok"] = e["section"] in sids
    if case["kind"] == "mixed": out["both_ok"] = bool(sids) and bool(pids)
    if case["kind"] in ("filtered", "multiturn") and last["action"] in ("list", "answer", "clarify") and not last["trace"].get("relaxed") and pids:
        ps = [ix.by_id[i] for i in pids if i in ix.by_id]
        out["constraint_ok"] = all(p["price"] <= e["max"] for p in ps) and all(e["color"] in p["colors"] for p in ps) and all(p["category"] == e["category"] for p in ps)
    if case["kind"] == "multiturn_clear":
        st = last["state"]; out["clear_ok"] = "color" not in st and "max_price" not in st and last["action"] in e["actions"]
    if case["kind"] in ("hinglish", "vague", "filtered", "multiturn") and last["action"] in ANYA: out["cited"] = bool(pids)
    return out
ANYA = {"list", "answer", "clarify", "both"}

def naive(bot, q):
    """Baseline: BM25 top-1 over the raw query, no filters, no gate. Always answers."""
    ix = bot.idx; toks = [t for t in re.findall(r"[a-z0-9]+", q.lower()) if len(t) > 2]
    bm = ix.bm25(toks, 5)
    if not bm: p = ix.P[0]
    else: p = ix.P[bm[0][0]]
    return {"reply": f"{p['title']} — {fmt_price(p['price'])} {format_citation('P', p['id'])}", "action": "answer", "cited": {}, "state": {}, "trace": {"ms": 0, "llm_tokens": 0, "relaxed": []}}

def pct(a, b): return f"{100 * a / b:5.1f}%" if b else "  n/a"
def summarize(rows, label):
    n = len(rows); g = lambda k: [r[k] for r in rows if k in r]
    print(f"\n== {label}: {n} cases")
    print(f"  action/refusal accuracy : {pct(sum(g('action_ok')), n)}")
    print(f"  hallucinated prices     : {sum(g('halluc'))}   (target 0)")
    print(f"  groundedness (clean)    : {pct(sum(g('grounded')), n)}")
    for k, nm in (("price_ok", "exact price correct"), ("trap_ok", "trap -> clarify"), ("section_ok", "policy section cited"), ("both_ok", "mixed: both cited"),
                  ("constraint_ok", "filters satisfied"), ("clear_ok", "multi-turn clear"), ("cited", "list/answer cited")):
        if g(k): print(f"  {nm:<24}: {pct(sum(g(k)), len(g(k)))} ({len(g(k))})")
    by = {}
    for r in rows: by.setdefault(r["kind"], []).append(r["action_ok"])
    print("  by kind: " + ", ".join(f"{k} {100 * sum(v) / len(v):.0f}%" for k, v in sorted(by.items())))

def main():
    ap = argparse.ArgumentParser(); D = Path(__file__).resolve().parent.parent / "data"
    ap.add_argument("--catalogue", default=str(D / "catalogue.json")); ap.add_argument("--policy", default=str(D / "policy.txt")); ap.add_argument("--out", default="eval_report.json")
    a = ap.parse_args(); bot = SachKart.from_files(a.catalogue, a.policy)
    cases = evalset.build(bot.idx.P, bot.idx.sections); print(f"{len(cases)} cases; dev={sum(c['split']=='dev' for c in cases)} holdout={sum(c['split']=='holdout' for c in cases)}")
    rows, lat, base_rows, toks = [], [], [], []
    for c in cases:
        st, res = {}, []
        for q in c["turns"]:
            r = bot.ask(q, st); st = r["state"]; res.append(r)
        s = score(bot, c, res); s.update(kind=c["kind"], split=c["split"], id=c["id"], action=res[-1]["action"], ms=res[-1]["trace"]["ms"], q=c["turns"][-1])
        rows.append(s); lat.append((res[-1]["action"], s["ms"])); toks.append(sum(r["trace"]["llm_tokens"] for r in res))
        nb = score(bot, c, [naive(bot, c["turns"][-1])]); nb.update(kind=c["kind"], split=c["split"]); base_rows.append(nb)
    for sp in ("dev", "holdout"):
        summarize([r for r in rows if r["split"] == sp], f"SachKart [{sp}]"); summarize([r for r in base_rows if r["split"] == sp], f"NAIVE top-1 BM25, no gate [{sp}]")
    ms = sorted(m for _, m in lat); p = lambda q: ms[min(len(ms) - 1, int(q * len(ms)))]
    print(f"\nLatency ms (no-LLM path): p50={p(.5):.1f} p95={p(.95):.1f} max={ms[-1]:.1f}")
    for act in sorted({a for a, _ in lat}):
        v = sorted(m for a_, m in lat if a_ == act); print(f"  {act:<8} n={len(v):<4} p50={v[len(v)//2]:.1f} p95={v[min(len(v)-1,int(.95*len(v)))]:.1f}")
    print(f"LLM tokens per query: avg={statistics.mean(toks):.1f} max={max(toks)}  | embedding calls: 0 (sparse n-gram lane; dense lane optional)")
    fails = [r for r in rows if not r["action_ok"] or r.get("halluc") or r.get("trap_ok") is False or r.get("price_ok") is False or r.get("constraint_ok") is False]
    print(f"\nFailures: {len(fails)} (first 15)");
    for r in fails[:15]: print("  ", r["split"], r["kind"], "|", r["q"], "->", r["action"])
    json.dump({"rows": rows, "baseline": base_rows}, open(a.out, "w"), default=str)

if __name__ == "__main__":
    buf = io.StringIO()
    class Tee:
        def write(self, x): buf.write(x); sys.__stdout__.write(x)
        def flush(self): sys.__stdout__.flush()
    with contextlib.redirect_stdout(Tee()): main()
    hdr = "# SachKart evaluation report (deliverable 5: latency + token cost)\n\nGenerated by `python scripts/run_eval.py`. Numbers are on the data in `data/` with self-made tests; re-run on the real catalogue before quoting them.\n\n```\n"
    Path(__file__).resolve().parent.parent.joinpath("report.md").write_text(hdr + buf.getvalue() + "```\n", encoding="utf-8")
