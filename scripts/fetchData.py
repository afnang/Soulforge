"""Download Deadlock hero and item data and save it as a versioned snapshot.

Run this on YOUR computer (it needs internet access):

    python scripts/fetchData.py --patch 2026-12-09

Data comes from the community Deadlock API (https://api.deadlock-api.com, see
/docs there). If the API moves again, edit the URLs at the top. We first ask
which game build is current, then request heroes and items for THAT build, so
both lists always come from the same game version. Nothing here is typed in by hand.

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

BASE_URL = "https://api.deadlock-api.com/v1/assets"
STEAM_INFO_URL = f"{BASE_URL}/steam-info"
HEROES_URL = f"{BASE_URL}/heroes"
ITEMS_URL = f"{BASE_URL}/items"


def getJson(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "soulforge/0.1"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def getList(url: str) -> list[dict]:
    data = getJson(url)
    if not isinstance(data, list):
        raise ValueError(f"Expected a list from {url}, got {type(data).__name__}")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--patch", required=True, help="label for this snapshot, e.g. 2026-12-09")
    args = parser.parse_args()

    steamInfo = getJson(STEAM_INFO_URL)
    clientVersion = int(steamInfo["client_version"])
    print(f"Current game build: {clientVersion} ({steamInfo.get('version_datetime')})")
    versionQuery = f"?client_version={clientVersion}"

    print(f"Fetching heroes from {HEROES_URL} ...")
    heroes = getList(HEROES_URL + versionQuery)
    print(f"  {len(heroes)} heroes")

    print(f"Fetching items from {ITEMS_URL} ...")
    items = getList(ITEMS_URL + versionQuery)
    print(f"  {len(items)} items (this list also contains abilities and upgrades)")

    snapshot = Snapshot(
        patchId=args.patch,
        source=BASE_URL,
        fetchedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        clientVersion=clientVersion,
        heroes=heroes,
        items=items,
    )
    path = saveSnapshot(snapshot)
    print(f"Saved {path}")
    print("Next: python scripts/inspectSnapshot.py --patch", args.patch)


if __name__ == "__main__":
    main()
