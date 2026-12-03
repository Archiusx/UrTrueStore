"""Single place for tunables. Calibrate COS_THR on the DEV split only."""
import os
CITE_PRODUCT = "[{id}]"          # <- Hour 0: change to whatever evaluate.py parses (e.g. "[P:{id}]", "(Source: {id})")
CITE_POLICY = "[POL:{id}]"
COS_THR = 0.10                    # top cosine below this AND no keyword hit => unsupported
MARGIN = 0.25                     # relative RRF gap needed for "one clear match"
LIST_N = 4                        # max items in clarify / list replies
USE_LLM = os.environ.get("SACHKART_LLM", "0") == "1"   # off by default (see README)
LLM_MAX_TOKENS = 150
