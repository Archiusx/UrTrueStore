import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sachkart.engine import SachKart
D = Path(__file__).resolve().parent.parent / "data"
bot = SachKart.from_files(D / "catalogue.json", D / "policy.txt"); st = {}
print("SachKart CLI (ctrl-c to exit). Prefix with ? to show trace.")
while True:
    try: q = input("you> ")
    except (EOFError, KeyboardInterrupt): break
    show = q.startswith("?"); q = q.lstrip("?")
    r = bot.ask(q, st); st = r["state"]; print(r["reply"], f"\n[{r['action']} {r['trace']['ms']}ms]")
    if show: print(json.dumps(r["trace"], indent=1, default=str))
