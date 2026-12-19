"""Launch queued AutoScientist runs (user-approved batch 18 Dec: 3a/3b/3c, shared cap 500 credits), retrying on the
platform's launch rate limit. Then watch every experiment until done. Log: runs/launch_queue.jsonl."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.adaption_train import client, dump, launch_kwargs  # noqa: E402

LOG = Path(__file__).resolve().parents[1] / "runs" / "launch_queue.jsonl"
DS = "5780cef7-0611-4a27-ac8b-845ce94247d3"
DS4 = "e02e0b87-bbf7-4c22-be7f-26aac023e55f"
DS5 = "de19c581-a024-41f0-b595-b9e90546384a"
QUEUE = [  # one launch per rate-limit window; next choice is made from results, not this list
    ("r6", dict(hp={"training_type": "lora", "train_on_inputs": False}, max_iter=3, mode="replace", ds=DS5)),
]
EXISTING = {}


def log(**kw):
    with open(LOG, "a", encoding="utf-8", newline="") as f:
        f.write(json.dumps({"t": time.strftime("%H:%M:%S"), **kw}, default=str) + "\n")
    print(time.strftime("%H:%M:%S"), kw, flush=True)


c = client()
exps = dict(EXISTING)
for tag, spec in QUEUE:
    kw = launch_kwargs(spec.get("ds", DS), spec["hp"], spec["max_iter"], tag, spec["mode"])
    for attempt in range(40):
        try:
            r = dump(c.autoscientist.create(**kw))
            exps[tag] = r["id"]
            log(tag=tag, launched=r["id"], status=r.get("status"), hp=kw.get("hyperparams"), max_iter=spec["max_iter"])
            break
        except Exception as e:  # rate limit or transient
            msg = str(e)
            log(tag=tag, attempt=attempt, error=msg[:300])
            if "429" not in msg and "rate" not in msg.lower() and "Too Many" not in msg:
                break
            import re as _re
            m = _re.search(r"after (\d+) seconds", msg)
            time.sleep(int(m.group(1)) + 20 if m else 150)

done = {}
while len(done) < len(exps):
    for tag, eid in exps.items():
        if tag in done:
            continue
        try:
            r = dump(c.autoscientist.get(eid))
        except Exception as e:
            log(tag=tag, poll_error=repr(e)[:200])
            continue
        if r.get("status") in ("succeeded", "failed", "cancelled", "canceled", "error"):
            done[tag] = r
            log(tag=tag, id=eid, status=r.get("status"), win=r.get("best_win_rate"),
                iters=r.get("iterations_completed"), hp=r.get("best_hyperparams"), error=r.get("error"))
    time.sleep(120)
print("ALL DONE", {t: (r.get("status"), r.get("best_win_rate")) for t, r in done.items()})
