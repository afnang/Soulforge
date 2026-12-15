"""Versioned game-data snapshots.

A snapshot is the raw hero and item data for ONE game patch, saved as JSON.
The engine never talks to the internet; it only reads snapshots. That keeps
game data (changes every patch) separate from rules (change rarely).

At this stage we deliberately keep heroes and items as plain dictionaries.
We want to look at the real data before deciding on strict models.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "patches"


class Snapshot(BaseModel):
    patchId: str = Field(min_length=1)
    source: str
    fetchedAt: str
    clientVersion: int | None = None  # game build number the data came from
    heroes: list[dict]
    items: list[dict]

    @field_validator("patchId")
    @classmethod
    def _safePatchId(cls, value: str) -> str:
        # patchId becomes a folder name, so keep it simple and safe.
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
        if not set(value) <= allowed:
            raise ValueError("patchId may only contain letters, digits, '.', '_' and '-'")
        return value


def saveSnapshot(snapshot: Snapshot, dataDir: Path = DATA_DIR, overwrite: bool = False) -> Path:
    """Save a snapshot. Refuses to replace saved data unless `overwrite` is True,
    because old patches are kept on purpose (to compare before and after)."""
    folder = dataDir / snapshot.patchId
    path = folder / "snapshot.json"
    if path.exists() and not overwrite:
        raise FileExistsError(f"Data for patch '{snapshot.patchId}' is already saved at {path}")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
    return path


def loadSnapshot(patchId: str, dataDir: Path = DATA_DIR) -> Snapshot:
    path = dataDir / patchId / "snapshot.json"
    if not path.exists():
        raise FileNotFoundError(f"No snapshot for patch '{patchId}' at {path}")
    return Snapshot.model_validate(json.loads(path.read_text(encoding="utf-8")))


def listPatches(dataDir: Path = DATA_DIR) -> list[str]:
    if not dataDir.exists():
        return []
    return sorted(p.parent.name for p in dataDir.glob("*/snapshot.json"))


def newestPatch(dataDir: Path = DATA_DIR) -> str | None:
    """The most recently saved patch, by when its file was written (not by name:
    "2026-12-9" sorts after "2026-12-10" alphabetically)."""
    paths = list(dataDir.glob("*/snapshot.json")) if dataDir.exists() else []
    if not paths:
        return None
    return max(paths, key=lambda p: p.stat().st_mtime).parent.name


def describeFields(records: list[dict]) -> dict[str, int]:
    """Count how often each top-level field appears. Handy for exploring new data."""
    counts: Counter[str] = Counter()
    for record in records:
        counts.update(record.keys())
    return dict(counts.most_common())
