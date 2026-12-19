"""Replay v9 and verify the words, units and catalogue evidence of every new family."""
from collections import Counter, defaultdict
import json

from gen import build_v9 as v9
from gen.focus_v9 import ABSENT, AMBIG, TIE, MISSING, UNKNOWN, FRAMES, NEW, number
from gen.noise_v8 import unpack
from gen.pools import TRAIN_INDUSTRIES
from orderpatch.core import execute
from orderpatch.numerals import parse_number
from scripts.audit_v5 import word_counts
from scripts.audit_v8 import audit


def classes(rows):
    counts = Counter()
    for row in rows:
        inp, out = unpack(row), json.loads(row["completion"])
        counts[row["lang"]] += 1
        counts[(out["clarify"] or {}).get("reason", out["decision"])] += 1
        counts["noise"] += "noise" in row
        counts["voice"] += "voice" in row.get("noise", ())
        if out["clarify"] and out["clarify"]["reason"] == TIE:
            counts["two candidates"] += len(out["clarify"]["candidates"]) == 2
        if not out["operations"]:
            continue
        if inp["pending"] and inp["pending"]["reason"] == TIE:
            counts["tie resolved"] += 1
        ops = out["operations"]
        repeat = ops[0]["op"] == "repeat_previous"
        live = {x["sku"] for x in inp["previous" if repeat else "current"]}
        counts["edited repeat"] += repeat and len(ops) > 1
        counts["multi edit"] += sum("sku" in op for op in ops) > 1
        kinds = set()
        for op in ops:
            if "qty" in op:
                counts[op["op"]] += 1
                if op["sku"] in live:
                    counts["live " + op["op"]] += 1
                    kinds.add(op["op"])
        counts["both live"] += len(kinds) == 2
    return counts


def amount(row, inp, bare, op, text):
    product, = [p for p in inp["catalogue"] if p["sku"] == op["sku"]]
    q = op["qty"]
    assert parse_number(text) == q or parse_number(text.rsplit(" ", 1)[0]) == q, (text, op)
    if parse_number(text) == q:
        assert product["base_unit"] == op["unit"]
        bare[row["id"], op["sku"]] = text
    else:
        assert inp["unit_aliases"][text.split()[-1]] == op["unit"]


def check_edit(group, inp, frame, bare, counts):
    assert group.keys() == {"add", "set"}
    versions = []
    for role in ("add", "set"):
        row, msg, out = group[role]
        ops = out["operations"]
        repeat = ops[0]["op"] == "repeat_previous"
        assert repeat == msg.startswith(frame.repeat + ", ")
        live = {x["sku"]: x["qty"] for x in inp["previous" if repeat else "current"]}
        lines = msg.removeprefix(frame.repeat + ", ").split(f" {frame.join} ")
        assert len(lines) in (1, 2)
        edits = ops[int(repeat):]
        assert len(set(o["sku"] for o in edits)) == len(lines)
        for line, op in zip(lines, edits, strict=True):
            p, = [p for p in inp["catalogue"] if p["sku"] == op["sku"]]
            old = live[op["sku"]] / p["units"][op["unit"]]
            assert old.is_integer() and old != op["qty"]
            templates = {"add": frame.add, "set": frame.total}[op["op"]]
            matches = []
            for ref in [p["name"], *p["aliases"]]:
                if ref not in line:
                    continue
                if sum(ref in [x["name"], *x["aliases"]] for x in inp["catalogue"]) != 1:
                    continue
                for cue, template in enumerate(templates):
                    start, end = template.format(p=ref, m="|", old=number(row["lang"], int(old))).split("|")
                    if line.startswith(start) and line.endswith(end):
                        text = line.removeprefix(start).removesuffix(end)
                        amount_text, _, unit = text.rpartition(" ")
                        if (text in (str(op["qty"]), number(row["lang"], op["qty"])) or
                                (amount_text in (str(op["qty"]), number(row["lang"], op["qty"]))
                                 and inp["unit_aliases"].get(unit) == op["unit"])):
                            matches.append((text, cue))
            assert len(matches) == 1, (line, matches, op)
            (text, cue), = matches
            amount(row, inp, bare, op, text)
            counts[row["lang"], op["op"], cue] += 1
        versions.append((lines, edits, execute(dict(inp, message=msg), out).final))
    (left, a, before), (right, b, after) = versions
    (j,) = [j for j, (x, y) in enumerate(zip(left, right, strict=True)) if x != y]
    assert a[j]["op"] == "add" and b == [dict(x, op="set") if k == j else x for k, x in enumerate(a)]
    assert before == dict(after, **{a[j]["sku"]: after[a[j]["sku"]] + live[a[j]["sku"]]})
    counts["edit", repeat, len(left)] += 1


def check_order(group, inp, frame, bare, counts):
    cat = inp["catalogue"]
    names = {p["sku"]: p["name"] for p in cat}
    live = {x["sku"] for x in inp["current"]}
    pending = inp["pending"]
    if pending:
        assert group.keys() == {"first", "second", "last", "option"}
        issue, message = pending, pending["message"]
    else:
        assert group.keys() == {"match", "absent", "tie"}
        _, message, out = group["tie"]
        issue = out["clarify"]
        assert not out["operations"] and len(issue["candidates"]) == 2
    assert issue["reason"] == TIE
    ids = issue["candidates"]
    shown = sorted(ids, key=lambda k: issue["question"].index(names[k]))
    assert live.isdisjoint(ids)
    counts["reversed", bool(pending)] += shown != ids
    start, end = frame.order.split("{}")
    head, *extra = message.split(", ")
    assert head.startswith(start) and head.endswith(end)
    body = head.removeprefix(start).removesuffix(end)
    shared = set.intersection(*(set(p["aliases"]) for p in cat if p["sku"] in ids))
    ref = max((a for a in shared if body.startswith(a+" ") or body.endswith(" "+a)), key=len)
    assert sorted(p["sku"] for p in cat if ref in p["aliases"]) == ids
    m = body.removeprefix(ref+" ").removesuffix(" "+ref)
    for role, (row, text, out) in group.items():
        if role == "tie":
            continue
        if role == "absent":
            assert not out["operations"] and out["clarify"]["reason"] == ABSENT
            assert out["clarify"]["candidates"] == []
            left, right = message.split(ref, 1)
            assert text.startswith(left) and text.endswith(right)
            missing = text.removeprefix(left).removesuffix(right)
            assert missing and missing in out["clarify"]["question"]
            assert all(missing not in p["name"].lower() and missing not in p["aliases"] for p in cat)
            counts["absent brand" if missing.endswith(" "+ref) else "absent product"] += 1
            continue
        op, *rest = out["operations"]
        assert op["op"] == "add" and op["sku"] in ids
        amount(row, inp, bare, op, m)
        if pending:
            reply, *more = text.split(", ")
            choices = dict(zip(frame.picks[:3], (0, 1, -1)))
            choices.update({frame.picks[3].format(j+1): j for j in range(len(ids))})
            if row["lang"] == "ta_roman" and len(ids) == 2:
                choices["pinnadi sonnadhu"] = -1
            assert shown[choices[reply]] == op["sku"]
            assert choices[reply] == {"first": 0, "second": 1, "last": -1, "option": choices[reply]}[role]
            counts["pick", len(ids), role] += 1
        else:
            more = []
            qualified = names[op["sku"]].split()[0].lower() + " " + ref
            assert text == message.replace(ref, qualified, 1)
            assert [p["sku"] for p in cat if qualified in p["aliases"]] == [op["sku"]]
        for line, edit in zip(extra + more, rest, strict=True):
            assert edit["op"] == "add" and edit["sku"] not in live | set(ids)
            prefix = names[edit["sku"]] + " "
            assert line.startswith(prefix)
            amount(row, inp, bare, edit, line[len(prefix):])


def check_boundary(group, inp, frame, bare):
    assert group.keys() == {"bare", AMBIG, MISSING, UNKNOWN}
    row, msg, out = group["bare"]
    op, = out["operations"]
    p, = [p for p in inp["catalogue"] if p["sku"] == op["sku"]]
    assert op["op"] == "add" and op["sku"] not in {x["sku"] for x in inp["current"]}
    prefix, end = frame.order.format(p["name"] + " |").split("|")
    m = msg.removeprefix(prefix).removesuffix(end)
    amount(row, inp, bare, op, m)
    for reason in (AMBIG, MISSING, UNKNOWN):
        _, text, out = group[reason]
        assert not out["operations"] and out["clarify"]["reason"] == reason
        assert out["clarify"]["candidates"] == [op["sku"]]
        if reason == AMBIG:
            assert text == prefix + f"{op['qty']}-{op['qty']+1}" + end
        else:
            unit = text.removeprefix(prefix + m + " ").removesuffix(end)
            assert text == prefix + m + " " + unit + end and unit
            code = inp["unit_aliases"].get(unit)
            assert (code is None) == (reason == UNKNOWN) and code not in p["units"]


def focus(rows, bare, split):
    groups, counts, stats = defaultdict(dict), Counter(), Counter()
    for r in rows:
        assert r["lang"] in FRAMES
        if "focus" not in r:
            continue
        inp = unpack(r)
        key = r["focus"], r["lang"], inp["business"]["id"]
        assert r["variant"] not in groups[key] and "noise" not in r
        groups[key][r["variant"]] = r, inp.pop("message"), json.loads(r["completion"])
    for (kind, lang, _), group in groups.items():
        inputs = [unpack(r) for r, _, _ in group.values()]
        for item in inputs:
            item.pop("message")
        assert all(item == inputs[0] for item in inputs)
        args = group, inputs[0], FRAMES[lang], bare
        if kind == "edit":
            check_edit(*args, counts)
        elif kind == "boundary":
            check_boundary(*args)
        else:
            check_order(*args, counts)
        stats[kind, lang] += 1
    print(split, "focus sets", stats, "details", {k: v for k, v in counts.items() if k[0] not in FRAMES})
    if split == "train":
        before, after = classes(v9.read("train_v8")), classes(rows)
        print("v8 classes", before, "v9 classes", after)
        for lang in NEW:
            assert after[lang] > 0 and after[lang] >= 1.5 * before[lang]
        for lang in FRAMES:
            assert all(stats[k, lang] for k in ("catalogue", "pick", "edit"))
            assert all(counts[lang, action, cue] for action in ("add", "set") for cue in range(4))
        assert {(r["lang"], r["industry"]) for r in rows} == {(l, i) for l in FRAMES for i in TRAIN_INDUSTRIES}
        words, _, _ = word_counts(rows, bare)
        for lang in NEW:
            print(lang, [words[lang][n] for n in range(1, 31)])
            assert all(words[lang][n] for n in range(1, 31))
        assert all(counts["edit", repeat, n] for repeat in (False, True) for n in (1, 2))
        assert counts["reversed", True] and counts["absent product"] and counts["absent brand"]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit(v9, 9, focus)
