"""Release-specific rows. Read only the logged aggregates outside OrderBench."""
from math import sqrt
from pathlib import Path
import re

from release.replay import BENCH

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs/RESULTS.md"
WEIGHTS = "89d79bebe528da4e9c655b67880e6086f07aad30d2cd8319f6bd4f2a2f9eeb92"
CONFIG = "4c6eb343f78b3e54780484b7baa493e9e432d21d9e5714a9028e7e9708f94b9a"
PREDICTIONS = {
    "base": "ba88d2c5f414c71401593460dfec22d790bd1f016e149d638666b198e797d02f",
    "ours": "3db469a37f2001d9c90b7cd39e39dfb6dfd5ae96ba2303c19d33068df2b173ab",
}


def logged_scores(stamps):
    if stamps["adapter_sha256"] != WEIGHTS or stamps["adapter_config_sha256"] != CONFIG:
        raise ValueError("the results log applies only to the frozen merge 7+10")
    log = LOG.read_text(encoding="utf-8")

    def counts(pattern):
        matches = re.findall(pattern, log, re.MULTILINE)
        if len(matches) != 1:
            raise ValueError(f"check the results log before importing {pattern}")
        return map(int, matches[0])

    base0, wrong0 = counts(r"^Fresh v0 \(300, independent\): base (\d+) .*?\nFresh wrong applied: .*base (\d+) ")
    base_h, wrong_h = counts(r"^base (\d+)/95 .*?wrong applied (\d+)/95 each;")
    fresh, fw, human, hw = counts(
        r"^merge 7\+10 guarded: bench 1312/1500 .*?; fresh v0 (\d+)/300, (\d+) wrong; external (\d+)/95, (\d+) wrong\.")
    raw_f, raw_h = counts(r"^Merge 7\+10 raw exact: OrderBench 1286/1500, fresh v0 (\d+)/300, external (\d+)/95\.")
    fresh_groups, guarded2, bw2, bg2 = counts(
        r"^Guarded fresh v0 groups: (\d+)/10\. Sealed v2 base guarded: (\d+)/300, (\d+) wrong, groups (\d+)/10\.")
    raw2, exact2, gw2, groups2, base2, invalid2 = counts(
        r"^Sealed fresh v2 result .*?merge 7\+10 raw (\d+)/300 .*?guarded (\d+)/300 .*?, (\d+) wrong .*\n"
        r"groups (\d+)/10\. Base raw (\d+)/300 .*?, (\d+) invalid\.")
    if exact2 < 225 or gw2 > 5 or raw2 - base2 < 45 or base2 + invalid2 > 300:
        raise ValueError("check sealed v2 confirmation before releasing")
    raw1, rw1, exact1, gw1, groups = counts(
        r"^Merge 7\+9 raw (\d+)/300 .*?wrong (\d+) .*?guard v3\.4 (\d+)/300 .*? (\d+) wrong .*?groups (\d+)/10")
    base1, invalid1, guarded1 = counts(r"^Base raw (\d+)/300 .*?, (\d+) invalid; guarded (\d+) ")

    def group_count(correct):
        if not 0 <= correct <= 10:
            raise ValueError("invalid group count")
        return dict(n=10, correct=correct)

    def row(n, exact, wrong=None, **extra):
        if not 0 <= exact <= n or wrong is not None and not 0 <= wrong <= n - exact:
            raise ValueError("inconsistent logged counts")
        return dict(overall=dict(n=n, correct=exact), wrong_applied=wrong, **extra)

    return {
        "fresh_v0": dict(base=row(300, base0, wrong0), ours=row(300, raw_f),
                         guarded=row(300, fresh, fw, counterfactual_groups=group_count(fresh_groups))),
        "external_v0": dict(base=row(95, base_h, wrong_h), ours=row(95, raw_h),
                            guarded=row(95, human, hw)),
        "fresh_v2": dict(base=row(300, base2, invalid=invalid2),
                         base_guarded=row(300, guarded2, bw2, counterfactual_groups=group_count(bg2)),
                         ours=row(300, raw2),
                         guarded=row(300, exact2, gw2, counterfactual_groups=group_count(groups2))),
        "fresh_v1": dict(model="merge 7+9", historical=True,
                         base=row(300, base1, invalid=invalid1), base_guarded=row(300, guarded1),
                         ours=row(300, raw1, rw1),
                         guarded=row(300, exact1, gw1, counterfactual_groups=group_count(groups))),
    }


def artifact_hashes():
    log = LOG.read_text(encoding="utf-8")
    fields = {}
    for key, label in (("gguf", "GGUF"), ("demo_recording", "Demo recording")):
        values = re.findall(rf"^{label} SHA-256: (TBD|[a-f0-9]{{64}})$", log, re.MULTILINE)
        if len(values) != 1:
            raise ValueError(f"expected one round 2 {label} hash")
        fields[key + "_sha256"] = values[0]
    return fields


def selection_table():
    log = LOG.read_text(encoding="utf-8")
    start = log.index("| Candidate | OrderBench / 1500 | Fresh v0 / 300 |")
    table = log[start:log.index("\n\n", start)]
    if len(table.splitlines()) != 7:
        raise ValueError("check round 2 selection table")
    return table


def wilson(hits, n):
    z = 1.959963984540054
    center = hits + z*z/2
    radius = z * sqrt(hits * (1 - hits/n) + z*z/4)
    return " to ".join(f"{(center + offset)/(n + z*z):.1%}" for offset in (-radius, radius))


def final_tables(results):
    if {k: v["sha256"] for k, v in results["predictions"].items()} != PREDICTIONS:
        raise ValueError("expected the frozen merge 7+10 and matched base predictions")

    def rate(x, n, digits=1):
        return "NR" if x is None else f"{x}/{n} ({x/n:.{digits}%})"

    def exact(row):
        return rate(row["correct"], row["n"])

    sealed = results["fresh_v2"]
    selected = results[BENCH]["guarded"]
    fresh = results["fresh_v0"]["guarded"]
    external = results["external_v0"]["guarded"]
    selection = selection_table()
    counts = " | ".join(f"{r['overall']['correct']} / {r['wrong_applied']}" for r in (selected, fresh, external))
    if f"| Merge 7+10 | {counts} | {selected['counterfactual_groups']['correct']} |" not in selection:
        raise ValueError("round 2 selection disagrees with release scores")
    rows = [
        "| Set | System | Exact | Wrong applies / all |",
        "|---|---|---:|---:|",
    ]
    for key, label in (("fresh_v2", "Sealed fresh v2"), (BENCH, "OrderBench-IN v0"),
                       ("fresh_v0", "Fresh v0"), ("external_v0", "Private human-written"),
                       ("fresh_v1", "Historical sealed fresh v1")):
        merge = "7+9" if key == "fresh_v1" else "7+10"
        for system, title in (("base", "Base raw"), ("base_guarded", "Base + v3.5"),
                              ("ours", f"{merge} raw"), ("guarded", f"**{merge} guarded**")):
            report = results[key].get(system)
            if report is None:
                continue
            overall = report["overall"]
            wrong = rate(report["wrong_applied"], overall["n"], 2)
            rows.append(f"| {label} | {title} | {exact(overall)} | {wrong} |")

    private = results["external_v0"]
    raw, guarded = (private[k]["overall"]["correct"] for k in ("ours", "guarded"))
    rows.extend([
        "",
        "NR means the results log gives no count. It also lacks guarded base rows for fresh v0 and the private set.",
        f"On sealed v2, the guarded merge passed {exact(sealed['guarded']['counterfactual_groups'])} groups",
        f"against {exact(sealed['base_guarded']['counterfactual_groups'])} for the guarded base.",
        "",
        "The 95 private messages are a development set. No text is released.",
        f"The 95% Wilson intervals are {wilson(raw, 95)} for raw exact and",
        f"**{wilson(guarded, 95)} for guarded exact**. For guarded wrong applies,",
        f"the interval is {wilson(private['guarded']['wrong_applied'], 95)}.",
        "These intervals assume independent cases. Related messages and model selection add uncertainty.",
        "",
        "### Selection round 2",
        "",
        "Guarded exact / wrong edits on the development sets. Groups require every case to pass.",
        "",
        selection,
        "",
        "Run 11 exceeded the 2% safety limit. Its adapter config said 4B but the weights were 9B.",
        "Run 10 missed the private band (at least 59). Merge 5+7 missed the fresh band (at least 232).",
        "Both finalists had a worst wrong-edit rate of 1/95. Merge 7+10 won on groups, 59 against 58.",
        f"It also passed {exact(fresh['counterfactual_groups'])} groups on fresh v0. Sealed sets did not enter the ranking.",
        "",
        "### OrderBench-IN v0 by split",
        "",
        "Data v9 added Marathi and Telugu. The split named ‘Unseen language’ is no longer",
        "unseen for run 10 or merge 7+10.",
        "",
        "| Split | Base raw exact | 7+10 raw exact | 7+10 guarded exact | Wrong raw / all | Wrong guarded / all |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    bench = results[BENCH]
    for key, name in (("new_catalogue", "New catalogue"), ("counterfactual", "Counterfactual"),
                      ("unseen_industry", "Unseen industry"), ("unseen_language", "Unseen language"),
                      ("multi_turn", "Multi-turn"), ("noisy_transcript", "Noisy transcript")):
        b, r, g = (bench[k]["by_split"][key] for k in ("base", "ours", "guarded"))
        rows.append(f"| {name} | {exact(b)} | {exact(r)} | {exact(g)} | "
                    f"{rate(r['wrong_applied'], r['n'], 2)} | {rate(g['wrong_applied'], g['n'], 2)} |")
    b, r, g = (bench[k] for k in ("base", "ours", "guarded"))
    held = r["predicted_apply"] - g["predicted_apply"]
    blocked = r["wrong_applied"] - g["wrong_applied"]
    rows.extend([
        "",
        "Each OrderBench counterfactual group tests one message against five catalogues. All five must pass.",
        f"The base passed {exact(b['counterfactual_groups'])} groups. The merge passed",
        f"{exact(r['counterfactual_groups'])} raw and {exact(g['counterfactual_groups'])} guarded.",
        f"The merge was weaker on Marathi and Telugu. It scored {exact(g['by_language']['marathi'])}",
        f"and {exact(g['by_language']['telugu'])} respectively with the guard.",
        "",
        f"The raw base returned {b['invalid']:,} invalid answers. Of its valid edits, "
        f"{rate(b['wrong_applied'], b['predicted_apply'], 2)} were wrong.",
        f"The merge returned {r['invalid']} invalid answers. Wrong edits fell from",
        f"{rate(r['wrong_applied'], r['predicted_apply'], 2)} of valid edits to "
        f"{rate(g['wrong_applied'], g['predicted_apply'], 2)}.",
        f"The guard stopped {blocked} wrong edits and held {held - blocked} correct ones.",
    ])
    return "\n".join(rows)


def render_document(path, results, *, update=False):
    start, end = "<!-- scores -->", "<!-- /scores -->"
    text = path.read_text(encoding="utf-8")
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValueError(f"missing score boundaries in {path}")
    rendered = text.split(start)[0] + start + "\n" + final_tables(results) + "\n" + end + text.split(end)[1]
    if text != rendered:
        if not update:
            raise ValueError(f"stale scores in {path.name}, rerun collection with --update-docs")
        path.write_text(rendered, encoding="utf-8", newline="")
    return rendered
