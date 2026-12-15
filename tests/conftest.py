"""Shared test setup: the real game data most tests check against.

pytest reads this file automatically. Expected numbers in the tests come from
the 2026-12-09 download (game build 6899). Tests that need that data are
skipped, not failed, if it hasn't been downloaded.
"""

import pytest

from soulforge.models import parseGameData
from soulforge.snapshot import DATA_DIR, loadSnapshot

PATCH = "2026-12-09"


@pytest.fixture(scope="session")
def snapshot():
    if not (DATA_DIR / PATCH / "snapshot.json").exists():
        pytest.skip(f"game data for {PATCH} not downloaded")
    return loadSnapshot(PATCH)


@pytest.fixture(scope="session")
def gameData(snapshot):
    return parseGameData(snapshot)
