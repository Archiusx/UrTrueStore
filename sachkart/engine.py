import os, re, time
from difflib import SequenceMatcher
from . import config, compose as C, llm, groq, nlp
from .lexicon import NEEDS, STRICT, POLICY_WORDS as L_POL, OVERVIEW_WORDS as L_OV
from .adapter import load_catalogue, load_policy, format_citation as cite, citation_regexes
from .audit import audit, note_ok
from .index import Index
from .parse import parse, update_state, CLEAR
from .policy import search_policy
from .textutil import tokens, stem, fmt_price, STOP

RELAX_ORDER = ["size", "color", "material", "max_price", "min_price"]   # never relax category; budget relaxed last and disclosed

def rrf(*lists, k=60):
    s = {}
    for ids in lists:
        for r, i in enumerate(ids): s[i] = s.get(i, 0) + 1 / (k + r + 1)
    return s

class SachKart:
    def __init__(self, products, sections):
        self.idx = Index(products, sections)
        self.cat_names = sorted(self.idx.cats, key=lambda c: c)
        self.cat_stats = {}       # category -> {n, min product, max product}: backs the "what do you sell" overview
        for p in self.idx.P:
            s = self.cat_stats.setdefault(p["category"], {"n": 0, "min": p, "max": p}); s["n"] += 1
            if p["price"] < s["min"]["price"]: s["min"] = p
            if p["price"] > s["max"]["price"]: s["max"] = p
    @classmethod
    def from_files(cls, cat_path, pol_path):
        bot = cls(load_catalogue(cat_path), load_policy(pol_path))
        if os.environ.get("SACHKART_EMBED"):          # optional dense lane (provided embedder); recalibrate config.COS_THR on DEV after enabling
            from .embed import attach_dense
            attach_dense(bot.idx)
        return bot

    # ---------- product search with filter relaxation
    def _search(self, filters, terms):
        ix = self.idx; notes = []
        f = dict(filters); cand = ix.candidates(f)
        if not cand:   # relax ONE filter at a time (first single drop that works); else drop cumulatively. Always disclosed.
            for k in RELAX_ORDER:
                if k in f:
                    g = {a: b for a, b in f.items() if a != k}; c = ix.candidates(g)
                    if c: notes.append((k, f[k])); f, cand = g, c; break
            else:
                for k in RELAX_ORDER:
                    if cand: break
                    if k in f: notes.append((k, f.pop(k))); cand = ix.candidates(f)
        bm = ix.bm25(terms) if terms else []
        cs = ix.cos(" ".join(terms)) if terms else []
        stats = {"bm25_hits": len(bm), "top_cos": cs[0][1] if cs else 0.0, "cands": len(cand)}
        bm_c = [i for i, _ in bm if i in cand]; cs_c = [i for i, _ in cs if i in cand]
        sc = rrf(bm_c, cs_c)
        if sc: ranked = sorted(sc, key=lambda i: -sc[i])
        else:   # soft needs never refuse: fall back to filtered candidates by rating
            ranked = sorted(cand, key=lambda i: -((ix.P[i]["rating"] or 0), ix.P[i]["rating_count"] or 0)[0]) if cand else []
            sc = {i: 0.0 for i in ranked}
            stats["no_text_hit"] = bool(terms and cand)
        if any(k == 'max_price' for k, _ in notes): ranked = sorted(ranked, key=lambda i: ix.P[i]['price'])   # nearest to budget first
        return ranked, sc, notes, stats, f

    def _exact_title(self, P, ranked):
        qt = set(tokens(P["raw"])); m = []
        for i in ranked[:50]:
            tt = set(tokens(self.idx.P[i]["title"]))
            if len(tt) >= 3 and tt <= qt: m.append((len(tt), i))
        if not m: return []
        best = max(n for n, _ in m)          # longest title wins ("Jet Black Neckband" beats "Black Neckband")
        return [i for n, i in m if n == best]

    def ask(self, query, state=None):
        return self._ask(query, state, 0, None)

    def _ask(self, query, state=None, depth=0, extra_notes=None):
        t0 = time.perf_counter(); state = dict(state or {}); ix = self.idx
        trace = {"query": query, "llm_tokens": 0, "llm_calls": 0, "llm_ms": 0.0, "route": None}
        def llm_note(tok, ms, model):
            trace["llm_tokens"] += tok or 0; trace["llm_ms"] = round(trace["llm_ms"] + (ms or 0), 1)
            if model: trace["llm_calls"] += 1; trace["llm_model"] = model
        P = parse(query, ix, state); parts, action, allow = [], "answer", set()
        cited_hint = {}

        def finish(reply, action, new_state=None):
            base = reply
            if action in ("answer", "list", "clarify", "policy", "both") and groq.narrate_enabled():
                rp0, rs0 = citation_regexes()      # optional Groq lead-in sentence: facts stay code-written; sentence is lexically fenced (groq.narr_ok)
                pr = [ix.by_id[m.group("id")] for m in rp0.finditer(base) if m.group("id") in ix.by_id]
                sc = [ix.sec_by_id[m.group("id")] for m in rs0.finditer(base) if m.group("id") in ix.sec_by_id]
                if pr or sc:
                    extra = ("policy_sections: " + ", ".join(s["title"] for s in sc)) if sc else ""
                    text, tok, ms, model, why = groq.narrate(query, action, list(dict.fromkeys(r["title"] for r in pr)),
                                                             list(dict.fromkeys(r["category"] for r in pr)), extra)
                    llm_note(tok, ms, model); trace["narration"] = text or f"dropped ({why})"
                    if not model: trace["groq_error"] = groq.LAST_ERROR
                    if text: reply = text + "\n\n" + base
            ok, probs = audit(reply, ix.by_id, ix.sec_by_id, allow)
            if not ok and reply != base:
                ok2, probs2 = audit(base, ix.by_id, ix.sec_by_id, allow)
                if ok2: reply, ok, probs = base, True, []
            trace["audit"] = {"ok": ok, "problems": probs}
            if not ok:
                reply, action = ("Sorry, main is jawab ko catalogue se verify nahi kar paya, isliye nahi bata sakta. Kripya sawal dobara likhein.", "refuse")
            rp, rs = __import__("sachkart.adapter", fromlist=["x"]).citation_regexes()
            cited = {"products": [m.group("id") for m in rp.finditer(reply) if m.group("id") in ix.by_id],
                     "sections": [m.group("id") for m in rs.finditer(reply) if m.group("id") in ix.sec_by_id]}
            trace["ms"] = round((time.perf_counter() - t0) * 1000, 2)
            prods = [ix.by_id[i] for i in dict.fromkeys(cited["products"])]
            card = [{"id": p["id"], "title": p["title"], "price": p["price"], "stock": p["stock_raw"] or {True: "In stock", False: "Out of stock", None: ""}[p["stock"]],
                     "rating": p["rating"], "reviews": p["rating_count"], "category": p["category"], "colour": (p["colors"] or [None])[0]} for p in prods]
            return {"reply": reply, "products": card, "action": action, "state": new_state if new_state is not None else state, "cited": cited, "trace": trace}

        def overview_reply():
            trace["route"] = "categories"; allow.add(str(len(ix.P))); allow.add(str(len(self.cat_stats)))
            for s in self.cat_stats.values(): allow.add(str(s["n"]))
            return finish(C.overview(self.cat_stats, len(ix.P)), "answer", state)

        def nlp_route():
            lab, sc = nlp.intent(query); trace["nlp_intent"] = [lab, sc]
            if lab == "catalogue" and not P["categories"] and not P["policy_words"] and not P["new"]: return overview_reply()
            return None

        def rescue():
            """Groq understands the message ONLY where the rules would otherwise refuse/browse; output is validated, then re-run deterministically."""
            rr = nlp_route()
            if rr: return rr
            if depth or not groq.enabled(): return None
            d, tok, ms, model = groq.understand(query, self.cat_names, state, ix); llm_note(tok, ms, model)
            if not d: trace["groq_error"] = groq.LAST_ERROR; return None
            trace["llm_parse"] = d; it = d["intent"]
            if it == "catalogue": return overview_reply()
            if it == "out_of_scope": trace["route"] = "scope_out"; return finish(C.SCOPE, "refuse")
            if it == "chitchat": trace["route"] = "greeting"; return finish(C.GREET, "greeting")
            if it == "about": trace["route"] = "about"; return finish(C.ABOUT, "greeting")
            if it == "not_sold": return finish(C.refuse_oot(d.get("unsupported_item") or "", self.cat_names), "refuse", state)
            q2 = groq.canonical(d)
            if q2 and q2.lower() != query.strip().lower():
                unk = " ".join(t for t in P.get("unknown", []) if t.isalpha())
                notes = [f"Note: '{unk}' ko main catalogue data mein seedha verify nahi kar paya; aapke sawal ko category/keywords mein badal kar search kiya hai."] if unk else []
                r = self._ask(q2, state, depth + 1, notes); tr = r["trace"]
                tr["rewritten_from"] = query; tr["llm_parse"] = d
                tr["llm_tokens"] += trace["llm_tokens"]; tr["llm_calls"] += trace["llm_calls"]; tr["llm_ms"] = round(tr["llm_ms"] + trace["llm_ms"], 1)
                return r
            return None

        if P.get("empty"): trace["route"] = "empty"; return finish(C.EMPTY, "clarify")
        if P["greeting"]: trace["route"] = "greeting"; return finish(C.GREET, "greeting")
        if P.get("about"): trace["route"] = "about"; return finish(C.ABOUT, "greeting")
        if P["scope_out"]: trace["route"] = "scope_out"; return finish(C.SCOPE, "refuse")
        trace["parsed"] = {k: P[k] for k in ("intent", "ask", "categories", "new", "terms", "unknown", "needs", "policy_words") if k in P}

        ov_toks = set(P["toks"])
        if ov_toks and ov_toks <= (L_OV | STOP) and ov_toks & {"catalogue", "catalog", "catalouge", "inventory", "store", "shop", "dukan", "dukaan", "items", "item", "products", "product", "categories", "category", "types", "type", "kinds", "kind", "sections", "range", "collection", "sab", "sabhi", "saare", "saari", "all", "everything", "chizein", "cheezein", "chiz", "cheez", "saman", "samaan", "maal", "sell", "sells", "selling", "bechte", "bechta", "rakhte", "rakhta", "offer", "offers", "available", "availability", "milta", "milte", "milti", "milega", "konse", "kaunse", "konsa", "konsi", "kaunsi", "kaun", "kon", "total", "count"} \
                and not P["policy_words"] and "policy" not in ov_toks and set(P["new"]) <= {"in_stock"}:
            return overview_reply()
        if re.search(r"\b(which|what|kaun\s?si|konsi|konse|kaunse|kya|show|dikha\w*|batao|list)\b.*\b(categor\w*|type|types|chee?z\w*|chiz\w*|products|items|sell|bechte|catalogue|catalog|inventory|available|milta|milti|milega)\b|\bcategories\b|\bkya kya\b|\bkya[- ]?kya\b", P["raw"].lower()) and not P.get("categories") and not P["policy_words"] and not P["ask"]:
            return overview_reply()

        # ---------- direct product-ID lookup ("price of P5681"); unknown ID-like tokens are refused, never fuzzy-matched
        ids = list(dict.fromkeys(ix.id_lc[t] for t in P["toks"] if t in ix.id_lc))
        bad = [t for t in P["toks"] if re.fullmatch(r"[a-z]{1,3}\d{3,6}", t) and t not in ix.id_lc]
        if ids or bad:
            pb = None
            if P["policy_words"]:
                res = search_policy(ix.sections, P["toks"]); pb = C.policy_block([res[0][0]]) if res else None
            trace["route"] = "id"
            if ids and len(ids) == 1: body, act = C.card(ix.by_id[ids[0]], P["ask"]), "answer"
            elif ids: body, act = C.list_reply([ix.by_id[i] for i in ids[:config.LIST_N]], len(ids), "Yeh products mile hain:"), "list"
            else: body, act = C.id_missing(), "refuse"
            return finish("\n\n".join(x for x in (pb, body) if x), act, state)

        # ---------- policy path (independent of the product gate)
        pol_block = None
        if P["intent"] in ("policy", "both"):
            res = search_policy(ix.sections, P["toks"])
            wanted = {w for w in (L_POL.get(t) for t in P["toks"]) if w and w != "policy"}
            multi = [s for s in ix.sections if any(s["id"].startswith(w[:5]) for w in wanted)] if len(wanted) >= 2 else []
            top = multi[:3] if multi else [s for s, sc in res[:2] if sc >= res[0][1] * 0.6]
            pol_block = C.policy_block(multi[:3] if multi else top[:1] if len(top) == 1 or res[0][1] > 2 * (res[1][1] if len(res) > 1 else 0) else top) if res else None
            trace["policy_hits"] = [s["id"] for s, _ in res[:3]]
            if P["intent"] == "policy":
                trace["route"] = "policy"
                if P.get("used_item") and pol_block: pol_block = "Aapne used/khole hue item ke baare mein poocha hai; iske liye returns policy ka yeh hissa lagu hota hai:\n\n" + pol_block
                return finish(pol_block or C.policy_missing(), "policy" if pol_block else "refuse", {**state, "last_intent": "policy"})
            trace["route"] = "both"
        else: trace["route"] = "product"

        # ---------- product path
        if config.USE_LLM and not P["categories"] and len(P["known_core"]) < 1:
            d, tok = llm.parse_fallback(query); trace["llm_tokens"] += tok; trace["llm_parse"] = d
            if d.get("color"): P["new"]["color"] = str(d["color"]).lower()
            if d.get("max_price"): P["new"]["max_price"] = float(d["max_price"])
        if P["absent"]:   # brand/product we know is not stocked: refuse, then show nearest catalogue items only if a category matched
            msg = C.refuse_oot(" ".join(P["absent"]), self.cat_names)
            nterms = P["terms"] if P["categories"] else [stem(t) for t in P["absent"] if stem(t) in ix.vocab]
            if P["categories"] or nterms:
                r0, sc0, _, _, _ = self._search({"categories": P["categories"]} if P["categories"] else {}, nterms); near = [self.idx.P[i] for i in r0[:3]]
                if near: msg += ("\nNearest in our catalogue:\n" if P["categories"] else "\nClosest related items (not the same thing):\n") + "\n".join(C.line(p) for p in near)
            return finish((pol_block + "\n\n" if pol_block else "") + msg, "refuse", state)
        if P["unknown"] and not pol_block and not P.get("used_item") and groq.enabled() and not depth:    # rules unsure -> ONE compact LLM parse (cached, ~250 tokens)
            rr = rescue()
            if rr: return rr
        if P["unknown"] and not (P["categories"] or P["known_core"] or state.get("categories")):
            rr = None if pol_block else rescue()
            if rr: return rr
            msg = C.refuse_oot(" ".join(P["unknown"]), self.cat_names)
            return finish((pol_block + "\n\n" if pol_block else "") + msg, "refuse" if not pol_block else "both")
        if not P["has_product"] and not state.get("categories") and not state.get("terms"):
            rr = None if pol_block else rescue()
            if rr: return rr
            return finish((pol_block + "\n\n" if pol_block else "") + C.browse(self.cat_names), "clarify" if not pol_block else "both")

        if (P["cheap"] or P["best"] or P["pricey"]) and not P["needs"] and not P["terms"] and not P["categories"] and not state.get("categories"):
            return finish((pol_block + "\n\n" if pol_block else "") + C.ask_category(self.cat_names), "clarify" if not pol_block else "both", state)

        ns = update_state(state, P["new"], P["categories"]); ns.pop("last_intent", None)
        if P["terms"]:
            prev = [] if (P["categories"] and "terms" not in ns) else ns.get("terms", [])
            ns["terms"] = list(dict.fromkeys(prev + P["terms"]))[:14]
        filters = {"categories": ns.get("categories"), "max_price": ns.get("max_price"), "min_price": ns.get("min_price"),
                   "color": ns.get("color"), "size": ns.get("size"), "material": ns.get("material"), "not_material": ns.get("not_material"), "in_stock": ns.get("in_stock"), "out_of_stock": ns.get("out_of_stock")}
        filters = {k: v for k, v in filters.items() if v not in (None, "", [])}
        terms = ns.get("terms", [])
        for k in ("max_price", "min_price"):
            if k in filters: allow.add(f"{filters[k]:g}")
        if filters.get("size"): allow.add(str(filters["size"]))
        if not filters.get("categories") and not terms and not P["known_core"]:
            hint = f"Budget {fmt_price(float(filters['max_price']))} note kar liya. " if filters.get("max_price") else ""
            return finish((pol_block + "\n\n" if pol_block else "") + C.ask_category_budget(self.cat_names, hint), "clarify" if not pol_block else "both", ns)
        ranked, sc, notes, stats, used = self._search(filters, terms)
        trace.update({"filters": filters, "stats": stats, "relaxed": [k for k, _ in notes]})

        # unsupported: nothing in catalogue overlaps the query at all
        if not P["categories"] and not any(k in filters for k in ("color", "material", "size", "max_price", "min_price")) \
                and stats["bm25_hits"] == 0 and stats["top_cos"] < config.COS_THR:
            rr = None if pol_block else rescue()
            if rr: return rr
            msg = C.refuse_oot(" ".join(P["unknown"] or P["toks"][:3]), self.cat_names)
            return finish((pol_block + "\n\n" if pol_block else "") + msg, "refuse" if not pol_block else "both", state)
        if not ranked:
            ft = ", ".join(f"{k}={v}" for k, v in filters.items()) or "query"
            return finish((pol_block + "\n\n" if pol_block else "") + C.refuse_nomatch(ft, self.cat_names), "refuse" if not pol_block else "both", ns)
        # superlatives sort the WHOLE filtered set (not just the 12 best text matches), unless the shopper also gave specific words
        catstems = {s for c in (filters.get("categories") or []) for s in ix.cats[c]}
        spec = bool(P["needs"] or [t for t in P["known_core"] if stem(t) not in catstems]); sort_note = None
        def _resort(key):
            pool = ranked if not spec else ranked[:60]; chosen = sorted(pool, key=key); seen = set(chosen)
            return chosen + [i for i in ranked if i not in seen]
        if P["cheap"]:
            ranked = _resort(lambda i: (ix.P[i]["price"], -(ix.P[i]["rating"] or 0))); sort_note = "Note: results price ke hisaab se sabse sasta pehle dikhaye gaye hain."
        elif P["pricey"]:
            ranked = _resort(lambda i: (-ix.P[i]["price"], -(ix.P[i]["rating"] or 0))); sort_note = "Note: results price ke hisaab se sabse mehenga pehle dikhaye gaye hain."
        elif P["best"]:
            ranked = _resort(lambda i: (ix.P[i]["rating"] is None, -(ix.P[i]["rating"] or 0), -(ix.P[i]["rating_count"] or 0)))
            sort_note = "Note: 'best' ko main sirf listed rating (phir reviews ki sankhya) ke hisaab se rank karta hoon, isse zyada kuch claim nahi karta."
        hits = [ix.P[i] for i in ranked]; total = len(hits); allow.add(str(total)); allow.add(str(min(total, config.LIST_N)))

        # ---------- gate: none / many / one
        exact = self._exact_title(P, ranked)
        singular = P["ask"] and not P["discovery"] and not exact and not (P["cheap"] or P["best"] or P["pricey"])
        if len(exact) == 1: decision = "one"
        elif len(exact) > 1: decision = "many"; hits = [ix.P[i] for i in exact]; total = len(hits); allow.add(str(total))
        elif total == 1: decision = "one"
        elif singular: decision = "many"                       # trap gate: never pick a winner by score margin
        elif P["discovery"] or not P["ask"] or P["cheap"] or P["best"] or P["pricey"]:
            decision = "list"
        else:
            s = [sc[i] for i in ranked[:2]]; decision = "one" if s[0] and (s[0] - s[1]) / s[0] >= config.MARGIN else "many"
        trace["decision"] = decision

        # ---------- compose
        nlines = list(extra_notes or [])
        if sort_note: nlines.append(sort_note)
        for k, v in notes:
            if k == "size": nlines.append(f"Size {v} exact match structured data mein confirm nahi hua; closest matches dikha raha hoon.")
            elif k == "color": nlines.append(f"Colour '{v}' exact match nahi mila; closest matches dikha raha hoon.")
            elif k == "material": nlines.append(f"Material '{v}' exact match nahi mila; closest matches dikha raha hoon.")
            elif k == "max_price": nlines.append(f"Budget {fmt_price(float(v))} ke andar kuch nahi mila; nearest options budget se upar hain (price dekhiye)."); allow.add(f"{float(v):g}")
            elif k == "min_price": nlines.append(f"Minimum price {fmt_price(float(v))} ke upar kuch nahi mila; nearest options dikha raha hoon."); allow.add(f"{float(v):g}")
        if filters.get("not_material"): nlines.append(f"Filter: listed material '{filters['not_material']}' wale products hata diye (sirf product data mein likhe material ke basis par).")
        if P["unknown"]: nlines.append(f"Note: '{' '.join(P['unknown'])}' ko main product data mein verify nahi kar paya, isliye uska filter nahi lagaya; baaki query se matching items hain.")
        carried = [k for k in ("max_price", "color", "size", "material") if k in ns and k not in P["new"] and k in state]
        if "max_price" in carried: nlines.append(f"(Budget {fmt_price(ns['max_price'])} pichhle sawal se carry kiya.)"); allow.add(f"{ns['max_price']:g}")
        if "color" in carried or "material" in carried:
            nlines.append("(Pichhle sawal ke filters carry kiye: " + ", ".join(f"{k}={ns[k]}" for k in ("color", "material") if k in carried) + ".)")
        top = hits[:config.LIST_N]
        if decision == "list" and not notes and not sort_note and len(filters.get("categories") or []) > 1 and not any(a != b and a.lower().endswith(b.lower()) for a in filters["categories"] for b in filters["categories"]):     # several categories asked: show a fair mix, not one category only
            groups = {}
            for p in hits: groups.setdefault(p["category"], []).append(p)
            top = []
            while len(top) < config.LIST_N and any(groups.values()):
                for c in list(groups):
                    if groups[c] and len(top) < config.LIST_N: top.append(groups[c].pop(0))
        shown = [n for n in P["needs"] if NEEDS.get(n)]
        if decision == "one":
            p = top[0] if len(exact) != 1 else ix.P[exact[0]]
            body = C.card(p, P["ask"], filters.get("size"))
            if config.USE_LLM and p["description"]:
                bl, tok = llm.note(p["description"]); trace["llm_tokens"] += tok
                ok = [b for b in bl if note_ok(b, p["description"])]
                if ok: body += "\nNote: " + " ".join(ok)
            action = "answer"
        elif decision == "many":
            body = C.clarify_reply(top, total); action = "clarify"
        else:
            hdr = "Yeh options mile hain" + (f" ({', '.join(n for n in P['needs'] if n in NEEDS and NEEDS[n])} ke hisaab se rank kiye)" if shown else "") + ":"
            body = C.list_reply(top, total, hdr); action = "list"
        # soft-need evidence note (never refuse): say when the description does not mention the need
        if shown and top:
            blob = " ".join(f"{p['title']} {p['description']} {p['attr_text']}".lower() for p in top)
            miss = [n for n in shown if not any(t in blob for t in STRICT.get(n, NEEDS[n]))]
            if miss:
                what = ", ".join(f"{n} ({'/'.join(STRICT.get(n, NEEDS[n])[:3])})" for n in miss)
                nlines.append(f"Note: {what} kisi bhi dikhaye gaye option ke description mein explicitly likha nahi hai, isliye confirm nahi kar sakta; nearest options dikha raha hoon.")
        reply = "\n\n".join(x for x in [pol_block, "\n".join(nlines) if nlines else None, body] if x)
        if P["intent"] == "both": action = "both"
        return finish(reply, action, ns)
