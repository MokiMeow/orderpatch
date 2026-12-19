"""Offline Task 14 measurements. Run as python -B -m scripts.gains_audit."""
from __future__ import annotations

from array import array
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import struct
from time import perf_counter

from orderpatch.core import execute, parse_json, score_one
from orderpatch.prompt import SYSTEM, build_prompt, messages
from orderpatch.retrieve import normalize
from orderpatch.validate import validate_input
from scripts.score import read_records

ROOT = Path(__file__).resolve().parents[1]
KS = (5, 10, 15, 20, 30)
FIELDS = ("sku", "name", "aliases", "base_unit", "units")
BLOCK = 576  # T4 run 2, including the hybrid attention page alignment


def dev_cases():
    cases = {}
    with (ROOT / "data/dev_v3.jsonl").open(encoding="utf-8", newline="") as stream:
        for line in stream:
            row = json.loads(line)
            inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
            assert build_prompt(inp) == row["prompt"] and row["id"] not in cases
            cases[row["id"]] = dict(input=inp, output=json.loads(row["completion"]))
    return cases


def compact_chat(inp):
    """Positional JSON arrays, with the column order given once."""
    chat = messages(inp)
    rows = [[p[key] for key in FIELDS] for p in inp["catalogue"]]
    assert [dict(zip(FIELDS, row)) for row in rows] == inp["catalogue"]
    chat[0]["content"] += "\nCatalogue rows are arrays in the field order above."
    chat[1]["content"] = json.dumps({**inp, "catalogue": rows}, ensure_ascii=False, separators=(",", ":"))
    return chat


def literal_hits(inp):
    # Independent of the ranker. Look only at customer text, including blocked lines.
    turns = [inp["message"], (inp.get("pending") or {}).get("message", "")]
    query = [f" {normalize(t)} " for t in turns]
    return {p["sku"] for p in inp["catalogue"]
            if any(term and any(f" {term} " in t for t in query)
                   for term in map(normalize, (p["sku"], p["name"], *p["aliases"])))}


def coverage(stats, inp, out, short, k, literal):
    kept = {p["sku"] for p in short["catalogue"]}
    pins = {p["sku"] for p in inp["current"] + inp["previous"]}
    pins.update((inp["pending"] or {}).get("candidates", []))
    assert pins <= kept and short["catalogue"] == [p for p in inp["catalogue"] if p["sku"] in kept]
    validate_input(short)
    ops = {op["sku"] for op in out["operations"] if "sku" in op}
    clarify = out["clarify"] or {}
    candidates = set(clarify.get("candidates", []))
    need = ops | candidates
    # Hard-cap comparison: keep pins first, break excess literal ties in source order.
    rest = [p["sku"] for p in short["catalogue"] if p["sku"] not in pins]
    hard = pins | set(rest[:max(0, k - len(pins))])
    stats.update(items=len(kept), overflow=len(kept) > k, shortened=len(kept) < len(inp["catalogue"]),
                 op_hits=len(ops & kept), ops=len(ops), candidate_hits=len(candidates & kept),
                 candidates=len(candidates), positive=bool(need), complete=bool(need) and need <= kept,
                 hard_miss=len(need - hard), hard_bad=bool(need - hard))
    if need <= kept:
        assert execute(inp, out) == execute(short, out)
    if clarify.get("reason") == "not_in_catalogue":
        assert not need
        stats.update(absent=1, unchanged=len(kept) == len(inp["catalogue"]),
                     no_literal=not literal, no_literal_after=not (literal & kept),
                     lost_literal=bool(literal - kept))


def measure(cases, tok):
    stats = defaultdict(Counter)
    lengths = defaultdict(list)
    lexical = Counter()
    seen, reusable = set(), 0
    batch = []

    def flush():
        nonlocal reusable
        ids = tok([text for _, text in batch], add_special_tokens=False, return_attention_mask=False)["input_ids"]
        for (key, _), tokens in zip(batch, ids):
            lengths[key].append(len(tokens))
            if key == "full":
                for end in range(BLOCK, len(tokens), BLOCK):
                    prefix = array("I", tokens[:end]).tobytes()
                    if prefix in seen:
                        reusable += BLOCK
                    seen.add(prefix)
        batch.clear()

    def add(key, chat):
        batch.append((key, tok.apply_chat_template(chat, tokenize=False, add_generation_prompt=True,
                                                   enable_thinking=False)))

    for case in cases.values():
        inp, out = case["input"], case["output"]
        literal = literal_hits(inp)
        clarify = out["clarify"] or {}
        need = {op["sku"] for op in out["operations"] if "sku" in op} | set(clarify.get("candidates", []))
        pins = {line["sku"] for line in inp["current"] + inp["previous"]}
        pins.update((inp["pending"] or {}).get("candidates", []))
        lexical.update(no_hit_positive=bool(need) and not literal, outside_literal_and_pins=len(need - pins - literal))
        if case.get("group") and clarify.get("reason") == "not_in_catalogue":
            lexical.update(group_absent=1, group_no_hit=not literal)
        add("full", messages(inp))
        add("empty", messages({**inp, "catalogue": []}))
        add("no_units", messages({**inp, "unit_aliases": {}}))
        add("compact", compact_chat(inp))
        for k in KS:
            chat = messages(inp, retrieve_k=k)
            short = json.loads(chat[1]["content"])
            coverage(stats[k], inp, out, short, k, literal)
            add(k, chat)
            if k in (5, 10):
                add(f"compact{k}", compact_chat(short))
        if len(batch) >= 128:
            flush()
    if batch:
        flush()

    n = len(cases)
    print("literal check", dict(lexical))
    for k in (None, 5, 10):
        start = perf_counter()
        for case in cases.values():
            messages(case["input"], retrieve_k=k)
        print(f"messages k={k} {(perf_counter()-start)*1000/n:.3f} ms/case")
    total = sum(lengths["full"])
    system = len(tok.encode(SYSTEM, add_special_tokens=False))
    empty = sum(lengths["empty"])
    print(f"n={n} max={max(lengths['full'])} system={system} catalogue={(total-empty)/n:.2f} "
          f"rest={empty/n-system:.2f} of which unit aliases={(total-sum(lengths['no_units']))/n:.2f} "
          f"ideal reusable={reusable}/{total} ({reusable/total:.2%})")
    for key, values in lengths.items():
        print(f"{str(key):>10} mean={sum(values)/n:.2f} saved={1-sum(values)/total:.2%} "
              f"max={max(values)} >2048={sum(v > 2048 for v in values)}", dict(stats.get(key, {})))


def replay(cases):
    """Compare archived outputs by ID. No current guard import or model calls."""
    paths = ["out_orderpatch-eval2/op4b_run2", "out_orderpatch-eval2/op4b_run2_guarded",
             "kaggle_fast3/op4b_run1_fast", "out_orderpatch-fast/op4b_run1_con"]
    predictions = [read_records(ROOT / "runs" / (p + ".jsonl"), predictions=True) for p in paths]
    assert all(pred.keys() == cases.keys() for pred in predictions)
    counts = defaultdict(Counter)
    for key, case in cases.items():
        raw, guarded, first, constrained = [p[key] for p in predictions]
        r, g, a, b = [score_one(case, x) for x in (raw, guarded, first, constrained)]
        held = raw != guarded
        trigger = held or not r["valid"]
        group = "held" if held else ("invalid" if not r["valid"] else "unflagged")
        counts[group].update(n=1, miss=not r["correct"], wrong=r["wrong_applied"],
                             guarded_exact=g["correct"], guarded_wrong=g["wrong_applied"],
                             guarded_apply=g["pred_decision"] == "apply",
                             rescue1=not r["correct"] and a["correct"],
                             rescue_either=not r["correct"] and (a["correct"] or b["correct"]))
        if not r["valid"]:
            counts["invalid reasons"][r["error"].split()[0]] += 1
        # Policy uses only validity and predicted decision. Never promote a backup apply.
        fallback = a if trigger and a["pred_decision"] in ("clarify", "reject") else g
        counts["nonapply backup"].update(swaps=fallback is a, exact=fallback["correct"],
                                          wrong=fallback["wrong_applied"], invalid=not fallback["valid"])
        if not r["valid"] and r["error"].startswith("unit "):
            units = {p["sku"]: p["units"] for p in case["input"]["catalogue"]}
            sku = next(op["sku"] for op in parse_json(raw)["operations"]
                       if "unit" in op and op["unit"] not in units[op["sku"]])
            gold = case["output"]["clarify"] or {}
            counts["unit diagnostic"].update(
                n=1, matches=gold.get("reason") == "missing_unit_conversion" and gold["candidates"] == [sku])
    for name, values in counts.items():
        print(name, dict(values))


def adapter_inventory():
    # Safetensors stores a length-prefixed JSON header before the weight data.
    with (ROOT / "runs/run2_adapter_fixed/adapter_model.safetensors").open("rb") as stream:
        header = json.loads(stream.read(struct.unpack("<Q", stream.read(8))[0]))
    layers = defaultdict(set)
    params = 0
    for name, meta in header.items():
        if name.endswith(".weight"):
            parts = name.split(".")
            layers[parts[-3]].add(parts[parts.index("layers") + 1])
            rows, columns = meta["shape"]
            params += rows * columns
    print("run 2 adapter parameters", params, "layers per projection", {k: len(v) for k, v in layers.items()})


def main():
    os.environ.update(HF_HOME=str(ROOT / ".cache/hf"), HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      CUDA_VISIBLE_DEVICES="-1", RAYON_NUM_THREADS="2")
    from transformers import AutoTokenizer, __version__

    model = "Qwen/Qwen3.5-4B"
    tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
    print(model, __version__)
    adapter_inventory()
    bench = read_records(ROOT / "bench/orderbench_v0.jsonl")
    replay(bench)
    print("OrderBench-IN v0", flush=True)
    measure(bench, tok)
    print("dev_v3", flush=True)
    measure(dev_cases(), tok)


if __name__ == "__main__":
    main()
