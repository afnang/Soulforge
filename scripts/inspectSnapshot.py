"""Print a summary of a saved snapshot so we can see what the real data looks like.

    python scripts/inspectSnapshot.py --patch 2026-12-09
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soulforge.snapshot import describeFields, loadSnapshot  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patch", required=True)
    args = parser.parse_args()

    snap = loadSnapshot(args.patch)
    print(f"Patch {snap.patchId}, game build {snap.clientVersion} (fetched {snap.fetchedAt} from {snap.source})")
    print(f"Heroes: {len(snap.heroes)}   Items: {len(snap.items)}\n")

    print("Hero fields (field: how many heroes have it)")
    for field, count in describeFields(snap.heroes).items():
        print(f"  {field}: {count}")

    print("\nItem fields (field: how many items have it)")
    for field, count in describeFields(snap.items).items():
        print(f"  {field}: {count}")


if __name__ == "__main__":
    main()
