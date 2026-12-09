"""Download Deadlock hero and item data and save it as a versioned snapshot.

Run this on YOUR computer (it needs internet access):

    python scripts/fetchData.py --patch 2026-12-09

Data comes from the community Deadlock Assets API. The endpoint paths below
come from that project's public documentation; if the API changes, edit the
two URLs at the top. Nothing here is copied from game files by hand.

Deadlock and its assets belong to Valve. This project is not affiliated
with Valve.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soulforge.snapshot import Snapshot, saveSnapshot  # noqa: E402

BASE_URL = "https://assets.deadlock-api.com"
HEROES_URL = f"{BASE_URL}/v2/heroes"
ITEMS_URL = f"{BASE_URL}/v2/items"


def getJson(url: str) -> list[dict]:
    request = urllib.request.Request(url, headers={"User-Agent": "soulforge/0.1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if not isinstance(data, list):
        raise ValueError(f"Expected a list from {url}, got {type(data).__name__}")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--patch", required=True, help="label for this snapshot, e.g. 2026-12-09")
    args = parser.parse_args()

    print(f"Fetching heroes from {HEROES_URL} ...")
    heroes = getJson(HEROES_URL)
    print(f"  {len(heroes)} heroes")

    print(f"Fetching items from {ITEMS_URL} ...")
    items = getJson(ITEMS_URL)
    print(f"  {len(items)} items")

    snapshot = Snapshot(
        patchId=args.patch,
        source=BASE_URL,
        fetchedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        heroes=heroes,
        items=items,
    )
    path = saveSnapshot(snapshot)
    print(f"Saved {path}")
    print("Next: python scripts/inspectSnapshot.py --patch", args.patch)


if __name__ == "__main__":
    main()
