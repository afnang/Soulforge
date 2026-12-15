"""Tests for the snapshot layer.

The data below is FAKE and only exists to test the code. It is not Deadlock data.
"""

import os

import pytest
from pydantic import ValidationError

from soulforge.snapshot import (
    Snapshot,
    describeFields,
    listPatches,
    loadSnapshot,
    newestPatch,
    saveSnapshot,
)


def makeSnapshot(patchId: str = "test-patch") -> Snapshot:
    return Snapshot(
        patchId=patchId,
        source="unit-test",
        fetchedAt="2000-01-01T00:00:00+00:00",
        heroes=[{"id": 1, "name": "Fake Hero"}, {"id": 2, "name": "Other", "extra": True}],
        items=[{"id": 10, "name": "Fake Item"}],
    )


def testSaveThenLoadRoundTrips(tmp_path):
    original = makeSnapshot()
    saveSnapshot(original, dataDir=tmp_path)
    assert loadSnapshot("test-patch", dataDir=tmp_path) == original


def testMissingPatchRaisesClearError(tmp_path):
    with pytest.raises(FileNotFoundError, match="nope"):
        loadSnapshot("nope", dataDir=tmp_path)


def testListPatchesFindsSavedSnapshots(tmp_path):
    saveSnapshot(makeSnapshot("b-patch"), dataDir=tmp_path)
    saveSnapshot(makeSnapshot("a-patch"), dataDir=tmp_path)
    assert listPatches(dataDir=tmp_path) == ["a-patch", "b-patch"]


def testListPatchesEmptyWhenNoData(tmp_path):
    assert listPatches(dataDir=tmp_path / "does-not-exist") == []


@pytest.mark.parametrize("bad", ["", "../escape", "has space", "a/b"])
def testUnsafePatchIdsAreRejected(bad):
    with pytest.raises(ValidationError):
        makeSnapshot(bad)


def testDescribeFieldsCountsKeys():
    records = [{"id": 1, "name": "a"}, {"id": 2, "extra": 1}]
    assert describeFields(records) == {"id": 2, "name": 1, "extra": 1}


def testSavingTwiceUnderOneDateIsRefused(tmp_path):
    saveSnapshot(makeSnapshot(), dataDir=tmp_path)
    with pytest.raises(FileExistsError, match="already saved"):
        saveSnapshot(makeSnapshot(), dataDir=tmp_path)


def testOverwriteReplacesSavedData(tmp_path):
    saveSnapshot(makeSnapshot(), dataDir=tmp_path)
    newer = makeSnapshot().model_copy(update={"source": "newer"})
    saveSnapshot(newer, dataDir=tmp_path, overwrite=True)
    assert loadSnapshot("test-patch", dataDir=tmp_path).source == "newer"


def testNewestPatchGoesByWhenSavedNotByName(tmp_path):
    # Alphabetically "2026-12-9" comes after "2026-12-10", but 12-10 was saved later.
    older = saveSnapshot(makeSnapshot("2026-12-9"), dataDir=tmp_path)
    newer = saveSnapshot(makeSnapshot("2026-12-10"), dataDir=tmp_path)
    os.utime(older, (1_000_000, 1_000_000))
    os.utime(newer, (2_000_000, 2_000_000))
    assert newestPatch(dataDir=tmp_path) == "2026-12-10"


def testNewestPatchIsNoneWithoutData(tmp_path):
    assert newestPatch(dataDir=tmp_path / "does-not-exist") is None
