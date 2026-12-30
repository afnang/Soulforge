"""Tests for which items an upgrade is built from (2026-12-09 snapshot)."""

import pytest

from soulforge.webApi import buildCatalog


@pytest.fixture(scope="module")
def catalogItems(gameData):
    return {item["name"]: item for item in buildCatalog(gameData)["items"]}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Sharpshooter", {"Long Range", "High-Velocity Rounds"}),
        ("Opening Rounds", {"High-Velocity Rounds"}),
        ("Transcendent Cooldown", {"Superior Cooldown"}),  # direct parts only
        ("Superior Cooldown", {"Compress Cooldown"}),
        ("High-Velocity Rounds", set()),
    ],
)
def testComponentNames(catalogItems, name, expected):
    assert set(catalogItems[name]["componentNames"]) == expected


def testComponentsAreBuyableAndCheaper(catalogItems):
    """The page looks every component up in the catalog and subtracts its price."""
    upgrades = [item for item in catalogItems.values() if item["componentNames"]]
    assert len(upgrades) == 61
    for item in upgrades:
        assert sum(catalogItems[name]["cost"] for name in item["componentNames"]) < item["cost"]
