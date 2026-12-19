"""Propose a draft, or run 'python -m orderpatch review --help' or 'python -m orderpatch demo'."""
import argparse
import json
from pathlib import Path
import sys

from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.runtime import BackendError, FakeBackend, OpenAIBackend, TransformersBackend, new_request, propose


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["review"] and not any(arg.split("=")[0] == "--catalogue" for arg in argv):
        from orderpatch.review import main as review_main
        return review_main(argv[1:])
    if argv[:1] == ["demo"] and not any(arg.split("=")[0] == "--catalogue" for arg in argv):
        from orderpatch.demo import main as demo_main
        return demo_main(argv[1:])

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message")
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--columns", type=json.loads, help="JSON column map for CSV or XLSX")
    parser.add_argument("--unit-aliases", type=json.loads, help="JSON map of local unit words to codes")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--base-url", help="OpenAI-compatible API root including /v1 (default local Ollama)")
    group.add_argument("--transformers", metavar="PATH", help="local model directory")
    group.add_argument("--fixture", type=Path, help="offline test only, read a fixed model response")
    parser.add_argument("--model", default="orderpatch", help="HTTP server model name")
    parser.add_argument("--constrained", action="store_true", help="ask the HTTP server for JSON Schema decoding")
    args = parser.parse_args(argv)
    if args.constrained and (args.fixture or args.transformers):
        parser.error("--constrained requires the HTTP backend")
    try:
        imported = import_catalogue(args.catalogue, columns=args.columns, unit_aliases=args.unit_aliases)
        if args.fixture:
            backend = FakeBackend(args.fixture.read_text(encoding="utf-8"))
        elif args.transformers:
            backend = TransformersBackend(args.transformers)
        else:
            backend = OpenAIBackend(args.base_url or OpenAIBackend.base_url, args.model, args.constrained)
        result = propose(new_request(imported, args.message), backend)
    except (ValueError, OSError, ImportError, BackendError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
