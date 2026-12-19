"""Sample new contrasts and v8 noise within the standard blind quotas."""
from scripts.blind_v3 import export
from scripts.blind_v8 import stratify


def variant(row, default):
    if "focus" in row:
        return row["focus"], row["variant"]
    return stratify(row, default)


if __name__ == "__main__":
    export(9, variant)
