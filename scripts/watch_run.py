"""Poll one AutoScientist experiment until it finishes (or a time cap). Logs each poll to runs/run1_watch.jsonl."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.adaption_train import client, dump  # noqa: E402

exp, every, cap = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
out = Path(__file__).resolve().parents[1] / "runs" / f"watch_{exp[:8]}.jsonl"
c = client()
t0 = time.time()
last = None
while time.time() - t0 < cap:
    try:
        r = dump(c.autoscientist.get(exp))
    except Exception as e:  # keep polling through transient errors
        r = {"error": repr(e)}
    with open(out, "a", encoding="utf-8", newline="") as f:
        f.write(json.dumps({"t": time.strftime("%H:%M:%S"), **r}, default=str) + "\n")
    st = r.get("status")
    if st != last:
        print(time.strftime("%H:%M:%S"), "status", st, "iters", r.get("iterations_completed"),
              "win", r.get("best_win_rate"), "err", r.get("error"), flush=True)
        last = st
    if st in ("succeeded", "completed", "failed", "cancelled", "canceled", "error"):
        print(json.dumps(r, indent=1, default=str)[:2500])
        break
    time.sleep(every)
else:
    print("watch cap reached, status", last)
