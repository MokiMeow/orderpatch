"""Adaption client helper. Reads the API key from %USERPROFILE%/.adaption/key (never printed).

python scripts/adaption_client.py models
"""
import os
import sys
from pathlib import Path

from adaption import Adaption


def client() -> Adaption:
    key = (Path.home() / ".adaption" / "key").read_text(encoding="utf-8-sig").strip()
    return Adaption(api_key=key)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "models"
    c = client()
    if cmd == "models":
        res = c.autoscientist.list_models()
        items = getattr(res, "data", None) or getattr(res, "models", None) or res
        for m in items:
            d = m.model_dump() if hasattr(m, "model_dump") else m
            print(d)
    elif cmd == "datasets":
        for d in c.datasets.list():
            print(d.model_dump() if hasattr(d, "model_dump") else d)
    else:
        print("unknown command")


if __name__ == "__main__":
    main()
