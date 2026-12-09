"""Tests for the web page's data and the little local server.

Uses the real 2026-12-09 snapshot (game build 6899).
"""

import json
import threading
import urllib.error
import urllib.request

import pytest

from soulforge.models import parseGameData
from soulforge.snapshot import DATA_DIR, loadSnapshot
from soulforge.webApi import buildCatalog, buildStatSheet, friendlyStatName
from soulforge.webServer import makeServer

PATCH = "2026-12-09"
needsSnapshot = pytest.mark.skipif(
    not (DATA_DIR / PATCH / "snapshot.json").exists(), reason=f"snapshot {PATCH} not downloaded"
)


@pytest.fixture(scope="module")
def gameData():
    return parseGameData(loadSnapshot(PATCH))


@pytest.fixture(scope="module")
def serverUrl(gameData):
    server = makeServer(gameData, port=0)  # port 0 = any free port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def getUrl(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), error.read()


# ---- data the page receives


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("EMaxHealth", "Max health"),
        ("ETechPower", "Spirit power"),
        ("MODIFIER_VALUE_HEAL_AMP_CAST_PERCENT", "Heal amp cast percent"),
        ("EMoveAcceleration", "Move acceleration"),
    ],
)
def testFriendlyStatName(key, expected):
    assert friendlyStatName(key) == expected


@needsSnapshot
def testCatalogHasEveryHeroAndItemWithPictures(gameData):
    catalog = buildCatalog(gameData)
    assert catalog["clientVersion"] == 6899
    assert len(catalog["heroes"]) == 44
    assert len(catalog["items"]) == 173
    assert all(h["image"] and h["color"].startswith("#") for h in catalog["heroes"])
    assert all(i["image"] for i in catalog["items"])


@needsSnapshot
def testCatalogItemShowsBonusKinds(gameData):
    items = {i["name"]: i for i in buildCatalog(gameData)["items"]}
    kinds = {b["label"]: b["kind"] for b in items["Monster Rounds"]["bonuses"]}
    assert "always" in kinds.values() and "conditional" in kinds.values()


@needsSnapshot
def testStatSheetMatchesCalculator(gameData):
    sheet = buildStatSheet(gameData, "Haze", 10, ["Extra Health"])
    health = sheet["headline"][0]
    assert (health["key"], health["total"], health["label"]) == ("EMaxHealth", 1220, "estimated")
    assert [c["value"] for c in health["contributions"]] == [695, 315, 210]
    assert sheet["totalCost"] == 800
    assert sheet["soulsForLevel"] == gameData.hero("Haze").levelInfo["10"].requiredGold


@needsSnapshot
def testHeadlineAlwaysHasFourTiles(gameData):
    # Level 1, no items: spirit power and weapon damage have no sources yet.
    headline = buildStatSheet(gameData, "Haze", 1, [])["headline"]
    assert len(headline) == 4
    empty = [row for row in headline if row["label"] is None]
    assert all(row["total"] == 0 for row in empty)


# ---- the server


@needsSnapshot
def testServerGivesThePage(serverUrl):
    status, contentType, body = getUrl(serverUrl + "/")
    assert status == 200 and "text/html" in contentType
    assert b"Soulforge" in body


@needsSnapshot
def testServerGivesStats(serverUrl):
    status, contentType, body = getUrl(serverUrl + "/api/stats?hero=Haze&level=10&item=Extra%20Health")
    assert status == 200 and "application/json" in contentType
    assert json.loads(body)["headline"][0]["total"] == 1220


@needsSnapshot
@pytest.mark.parametrize(
    "query",
    ["hero=Nobody", "hero=Haze&level=99", "hero=Haze&level=abc", "hero=Haze&item=Not%20An%20Item"],
)
def testServerExplainsBadRequests(serverUrl, query):
    status, _, body = getUrl(serverUrl + "/api/stats?" + query)
    assert status == 400
    assert json.loads(body)["error"]


@needsSnapshot
def testServerDoesNotServeFilesOutsideWebFolder(serverUrl):
    status, _, body = getUrl(serverUrl + "/../pyproject.toml")
    assert b"[project]" not in body
