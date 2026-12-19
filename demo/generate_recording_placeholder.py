"""Capture server replies for offline replay. No example answers are supplied."""
import argparse
import json

from orderpatch import demo, prompt
from orderpatch.runtime import BackendError, OpenAIBackend
from orderpatch.validate import validate_input


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=demo.BASE_URL)
    parser.add_argument("--model", default="orderpatch")
    args = parser.parse_args(argv)
    backend = OpenAIBackend(args.base_url, args.model)
    target = demo.DEMO / "recorded.jsonl"
    rows = []
    try:
        if target.exists():
            parser.error(f"{target} already exists. Move it before recording again.")
        for key, (request, _) in demo.cases().items():
            validate_input(request)
            raw = backend.complete(prompt.messages(request))
            rows.append(dict(id=key, model=args.model, prompt_sha256=demo.prompt_digest(request), raw=raw))
        with target.open("x", encoding="utf-8", newline="") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (OSError, ValueError, BackendError) as exc:
        parser.error(str(exc))
    print(f"Saved {len(rows)} raw model replies to {target}")


if __name__ == "__main__":
    main()
