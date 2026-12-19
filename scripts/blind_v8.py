"""Export 280 training examples for independent review."""
from scripts.blind_v3 import export


def stratify(row, variant):
    if row["category"] == "apply":
        for tag in ("joined", "roman", "spoken", "delivery"):
            if tag in row.get("noise", ()):
                return tag
        if "pair" in row:
            return row["error_class"]
    return variant


if __name__ == "__main__":
    export(8, stratify)
