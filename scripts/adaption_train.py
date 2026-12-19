"""AutoScientist training for OrderPatch (agreed config, REVIEW_ASTRA_6). Key from ~/.adaption/key, never printed.

Steps:
  export     data/train_v1.jsonl -> data/upload/train_v1_pc.jsonl (prompt = chat-free prompt text, completion = JSON)
  upload     raw upload with explicit column mapping; prints dataset id
  verify     download the platform copy and compare row count + per-row hashes with the local file
  recommend  ask AutoScientist for recommended hyperparams (no training)
  launch     start ONE iteration (SPENDS CREDITS: requires --confirm-spend)
  status     experiment status / win rate
  download   fetch the LoRA adapter tar to runs/
Every call and its response is appended to runs/adaption_train_log.jsonl.
"""
from __future__ import annotations

import argparse
import os
import collections
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "runs" / "adaption_train_log.jsonl"
MODEL = "Qwen/Qwen3.5-4B"


def client():
    from adaption import Adaption
    return Adaption(api_key=(Path.home() / ".adaption" / "key").read_text(encoding="utf-8-sig").strip())


def log(step, payload):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8", newline="") as f:
        f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "step": step, "data": payload},
                           ensure_ascii=False, default=str) + "\n")


def dump(r):
    try:
        return json.loads(r.model_dump_json())
    except Exception:
        return str(r)


def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def export(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(src, encoding="utf-8") as f, open(dst, "w", encoding="utf-8", newline="") as g:
        for line in f:
            r = json.loads(line)
            g.write(json.dumps({"id": r["id"], "prompt": r["prompt"], "completion": r["completion"]},
                               ensure_ascii=False) + "\n")
            n += 1
    print(f"exported {n} rows to {dst}; sha256 {hashlib.sha256(dst.read_bytes()).hexdigest()}")


def launch_kwargs(dataset_id: str, hp_override: dict | None = None, max_iter: int = 1, tag: str = "",
                  hp_mode: str = "merge"):
    hp = {"training_type": "lora", "train_on_inputs": False, "learning_rate": 1e-4, "n_epochs": 1,
          "lora_r": 16, "lora_alpha": 32, "lora_trainable_modules": "all-linear",
          "lr_scheduler_type": "cosine", "warmup_ratio": 0.05}
    if hp_mode == "replace":
        hp = dict(hp_override or {})
    else:
        hp.update(hp_override or {})
    if hp.get("training_type") == "full":
        for k in ("lora_r", "lora_alpha", "lora_trainable_modules", "lora_dropout"):
            hp.pop(k, None)
    kw = dict(dataset_id=dataset_id, model=os.environ.get("OP_MODEL", MODEL), training_method="instruction", data_format="instruction",
              column_mapping={"prompt": "prompt", "completion": "completion"},
              augmentation_domain_rows=0, augmentation_general_rows=0,
              max_iterations=max_iter, target_win_rate=0.95,
              idempotency_key=f"orderpatch-{tag}-{dataset_id}" if tag else f"orderpatch-{dataset_id}")
    if hp:
        kw["hyperparams"] = hp
    return kw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["export", "upload", "verify", "recommend", "launch", "status", "cancel", "download"])
    ap.add_argument("--src", default="data/train_v1.jsonl")
    ap.add_argument("--file", default="data/upload/train_v1_pc.jsonl")
    ap.add_argument("--dataset")
    ap.add_argument("--experiment")
    ap.add_argument("--confirm-spend", action="store_true")
    ap.add_argument("--hp", default="{}", help="JSON hyperparam overrides")
    ap.add_argument("--hp-mode", default="merge", choices=["merge", "replace"])
    ap.add_argument("--max-iter", type=int, default=1)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    path = ROOT / a.file
    if a.step == "export":
        return export(ROOT / a.src, path)
    c = client()
    if a.step == "upload":
        r = c.datasets.upload_file(str(path), name=path.stem, processing_mode="raw",
                                   column_mapping={"prompt": "prompt", "completion": "completion"})
        log("upload", dump(r))
        print(dump(r))
    elif a.step == "verify":
        st = c.datasets.get_status(a.dataset)
        print("status:", dump(st))
        raw = c.datasets.download(a.dataset, file_format="jsonl").read().decode("utf-8-sig")
        remote = [json.loads(l) for l in raw.splitlines() if l.strip()]
        local = [json.loads(l) for l in open(path, encoding="utf-8")]
        print("rows remote", len(remote), "local", len(local), "remote columns", sorted(remote[0]) if remote else None)
        lp = {h(r["prompt"]) + h(r["completion"]) for r in local}
        rp = {h(r.get("original_prompt") or r.get("prompt") or "") + h(r.get("original_completion") or r.get("completion") or "") for r in remote}
        lc = collections.Counter(h(r["prompt"]) + h(r["completion"]) for r in local)
        rc = collections.Counter(h(r.get("original_prompt") or r.get("prompt") or "") + h(r.get("original_completion") or r.get("completion") or "") for r in remote)
        print("exact prompt+completion pairs matching:", len(lp & rp), "of", len(lp))
        enh = sum(1 for r in remote if r.get("enhanced_prompt") or r.get("enhanced_completion"))
        print("multiset equal:", lc == rc, "| rows with platform-generated text:", enh)
        log("verify", {"dataset": a.dataset, "file": a.file, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                       "remote": len(remote), "local": len(local), "match": len(lp & rp), "multiset_equal": lc == rc,
                       "enhanced_rows": enh})
    elif a.step == "recommend":
        r = c.autoscientist.recommend_hyperparams(dataset_id=a.dataset, model=MODEL)
        log("recommend", dump(r))
        print(json.dumps(dump(r), indent=1)[:3000])
    elif a.step == "launch":
        if not a.confirm_spend:
            sys.exit("refusing to launch training without --confirm-spend")
        kw = launch_kwargs(a.dataset, json.loads(a.hp), a.max_iter, a.tag, a.hp_mode)
        log("launch_request", kw)
        r = c.autoscientist.create(**kw)
        log("launch", dump(r))
        print(json.dumps(dump(r), indent=1)[:3000])
    elif a.step == "status":
        r = c.autoscientist.get(a.experiment)
        log("status", dump(r))
        print(json.dumps(dump(r), indent=1)[:3000])
    elif a.step == "cancel":
        r = c.autoscientist.cancel(a.experiment)
        log("cancel", dump(r))
        print(dump(r))
    elif a.step == "download":
        out = ROOT / "runs" / f"adapter_{a.experiment[:8]}.tar"
        out.write_bytes(c.autoscientist.download(a.experiment).read())
        log("download", {"path": str(out), "bytes": out.stat().st_size})
        print("saved", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
