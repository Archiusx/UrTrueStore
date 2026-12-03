"""Optional dense lane using the PROVIDED small embedding model (offline). Enable: SACHKART_EMBED=<local model dir or name>.
Needs sentence-transformers + numpy (not in requirements: the default build has zero deps). UNTESTED here (no model available):
run on the real machine, then recalibrate config.COS_THR / MARGIN on the DEV split only. Vectors are cached to .cache/ (precomputed, query-only at runtime)."""
import hashlib, os
from pathlib import Path

def attach_dense(index, model=None, cache_dir=".cache"):
    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer
    except Exception as e:
        print(f"[sachkart] dense lane unavailable ({e}); using sparse n-gram lane"); return False
    model = model or os.environ["SACHKART_EMBED"]
    docs = [f"{p['title']}. {p['category']}. {p['brand']}. {p['description']}" for p in index.P]
    key = hashlib.sha1((model + str(len(docs)) + docs[0] + docs[-1]).encode()).hexdigest()[:16]
    f = Path(cache_dir) / f"dense_{key}.npy"
    st = SentenceTransformer(model, device="cpu")
    if f.exists(): M = np.load(f)
    else:
        M = st.encode(docs, batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype("float32")
        f.parent.mkdir(exist_ok=True); np.save(f, M)
    def dense(text, limit=300):
        q = st.encode([text], normalize_embeddings=True, show_progress_bar=False)[0].astype("float32")
        s = M @ q; top = np.argsort(-s)[:limit]
        return [(int(i), float(s[i])) for i in top]
    index.dense = dense
    return True
