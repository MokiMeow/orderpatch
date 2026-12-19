"""Run the synthetic distributor demo through the regular inference pipeline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import mkdtemp

from orderpatch import core, prompt
from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.adapters.export import export_order
from orderpatch.runtime import BackendError, FakeBackend, OpenAIBackend, new_request, propose

DEMO = Path(__file__).resolve().parents[1] / "demo"
BASE_URL = "http://127.0.0.1:8080/v1"
NOTICE = "Tally/ONDC/GST previews are built from the published format, not tested live."

# The demo seller lists these measured products in single kg or litre packs.
# Keep the original quantities and UQCs for every other adapter.
SELLER_PACKS = {("G01", "KGS"): "G01-1kg", ("G02", "KGS"): "G02-1kg",
                ("G03", "LTR"): "G03-1L", ("G04", "KGS"): "G04-1kg"}


def read_rows(path):
    rows = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for number, line in enumerate(stream, 1):
            row = core.parse_json(line)
            key = row.get("id")
            if not isinstance(key, str) or not re.fullmatch("[a-z0-9_-]+", key) or key in rows:
                raise ValueError(f"{path} line {number} has a missing, invalid or duplicate id")
            rows[key] = row
    if not rows:
        raise ValueError(f"{path} is empty")
    return rows


def cases():
    shop = import_catalogue(DEMO / "catalogue.csv", unit_aliases={
        "peti": "BOX", "bori": "BAG", "ಕೆಜಿ": "KGS"})
    requests = {}
    for key, row in read_rows(DEMO / "messages.jsonl").items():
        if row.get("expected") not in core.DECISIONS or not row.get("message"):
            raise ValueError(f"invalid message or expected decision for {key}")
        request = new_request(shop, row["message"], current=row.get("current", []))
        requests[key] = request, row["expected"]
    return requests


def prompt_digest(request):
    data = json.dumps(prompt.messages(request), ensure_ascii=False, separators=(",", ":"))
    return sha256(data.encode("utf-8")).hexdigest()


def load_replay(path, requests):
    if not path.is_file():
        raise ValueError(f"Missing recording {path}. With a running model, run "
                         "python -m demo.generate_recording_placeholder first.")
    rows = read_rows(path)
    if rows.keys() != requests.keys():
        raise ValueError("recording IDs do not match demo/messages.jsonl")
    for key, (request, _) in requests.items():
        row = rows[key]
        if row.get("prompt_sha256") != prompt_digest(request) or not isinstance(row.get("raw"), str):
            raise ValueError(f"stale prompt or missing raw response for {key} in {path}")
    return rows


def ondc_preview(draft, catalogue):
    products = {p["sku"]: p for p in catalogue}
    counts, listings = [], []
    for line in draft:
        item = products[line["sku"]]
        listing = SELLER_PACKS.get((item["sku"], item["base_unit"]))
        if listing:
            item = dict(item, sku=listing, base_unit="PCS", units={"PCS": 1})
        listings.append(item)
        counts.append(dict(sku=item["sku"], qty=line["qty"]))
    return export_order(counts, listings, "ondc")


def write_exports(folder, key, draft, catalogue):
    files = {
        "tally.xml": export_order(draft, catalogue, "tally", number=key),
        "ondc.json": ondc_preview(draft, catalogue),
        "gst.json": export_order(draft, catalogue, "einvoice"),
        "csv": export_order(draft, catalogue, "csv"),
    }
    for suffix, content in files.items():
        (folder / f"{key}.{suffix}").write_text(content, encoding="utf-8", newline="")


def run(args):
    requests = cases()
    if args.replay:
        rows = load_replay(args.replay, requests)
        print(f"Offline replay from {args.replay}")
    else:
        backend = OpenAIBackend(args.base_url, args.model)
        print(f"Live demo with {args.model} at {args.base_url}")
    print(f"{prompt.PROMPT_VERSION} | guard v3.5 | {NOTICE}")
    folder = None
    errors = matches = 0
    for key, (request, expected) in requests.items():
        print(f"\n[{key}] {request['message']}", flush=True)
        if args.replay:
            backend = FakeBackend(rows[key]["raw"])
        try:
            result = propose(request, backend)
        except core.InvalidOutput as exc:
            print(f"  Invalid model response ({exc}). No changes or exports.")
            errors += 1
            continue
        decision = result["decision"]
        matches += decision == expected
        hold = " | held by guard" if result["held_by_guard"] else ""
        print(f"  Decision {decision} (expected {expected}){hold}")
        if result["question"]:
            print(f"  Ask buyer  {result['question']}")
        draft = result["draft_after"]
        catalogue = request["catalogue"]
        print("  Draft" if draft else "  Empty draft")
        before = {line["sku"]: line["qty"] for line in request["current"]}
        for line in json.loads(export_order(draft, catalogue)):
            previous = before.get(line["sku"])
            change = f" (was {previous:g})" if previous and previous != line["qty"] else ""
            print(f"    {line['sku']}  {line['name']}  {line['qty']:g} {line['unit']}{change}")
        if decision == "apply" and draft:
            if folder is None:
                out = DEMO / "out"
                out.mkdir(exist_ok=True)
                folder = Path(mkdtemp(prefix="run-", dir=out))
            write_exports(folder, key, draft, catalogue)
    print(f"\n{matches}/{len(requests)} decisions matched expectations.")
    if folder:
        print(f"Draft previews saved in {folder}")
    if errors:
        raise ValueError(f"{errors} invalid model response(s)")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m orderpatch demo", description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--base-url", default=BASE_URL, help=f"API root (default {BASE_URL})")
    source.add_argument("--replay", type=Path, help="offline recording, e.g. demo/recorded.jsonl")
    parser.add_argument("--model", default="orderpatch", help="served model name")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        run(args)
    except (ValueError, OSError, BackendError) as exc:
        parser.error(str(exc))
