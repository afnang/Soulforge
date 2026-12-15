"""Download Deadlock hero and item data and save it as a versioned snapshot.

Run this on YOUR computer (it needs internet access). Use today's date:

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

from soulforge.models import parseGameData
from soulforge.snapshot import Snapshot, listPatches, saveSnapshot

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
    parser.add_argument("--patch", required=True, help="label for this snapshot: today's date, e.g. 2026-12-09")
    parser.add_argument("--overwrite", action="store_true", help="replace data already saved under this date")
    args = parser.parse_args()

    # Check before downloading, so nothing is wasted and nothing is lost.
    if args.patch in listPatches() and not args.overwrite:
        sys.exit(
            f"Problem: data for '{args.patch}' is already saved, and old data is kept on purpose.\n"
            f"Use today's date instead, or add --overwrite to replace it."
        )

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
    path = saveSnapshot(snapshot, overwrite=args.overwrite)
    print(f"Saved {path}")

    # Check the new data matches what Soulforge understands, and say so plainly if not.
    try:
        parseGameData(snapshot)
    except ValueError as error:
        print(f"\nWarning: {error}")
        return
    print("Data checked: Soulforge can read it.")
    print("Next: python scripts/inspectSnapshot.py --patch", args.patch)


if __name__ == "__main__":
    main()
