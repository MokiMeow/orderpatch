"""Use the v4 review quotas and exclude all v4 training IDs."""
from scripts.blind_v3 import export


if __name__ == "__main__":
    export(5)
