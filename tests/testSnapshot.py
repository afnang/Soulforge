"""Tests for the snapshot layer.

The data below is FAKE and only exists to test the code. It is not Deadlock data.
"""

import pytest
from pydantic import ValidationError

from soulforge.snapshot import (
    Snapshot,
    describeFields,
    listPatches,
    loadSnapshot,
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
