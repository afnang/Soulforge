"""Tests for the web page's data and the little local server.

Uses the real 2026-12-09 snapshot (game build 6899).
"""

import json
import threading
import urllib.error
import urllib.request

import pytest

from soulforge.webApi import buildCatalog, buildStatSheet, friendlyStatName
from soulforge.webServer import makeServer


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


def testCatalogHasEveryHeroAndItemWithPictures(gameData):
    catalog = buildCatalog(gameData)
    assert catalog["clientVersion"] == 6899
    assert len(catalog["heroes"]) == 44
    assert len(catalog["items"]) == 173
    assert all(h["image"] and h["color"].startswith("#") for h in catalog["heroes"])
    assert all(i["image"] for i in catalog["items"])


def testCatalogItemShowsBonusKinds(gameData):
    items = {i["name"]: i for i in buildCatalog(gameData)["items"]}
    kinds = {b["label"]: b["kind"] for b in items["Monster Rounds"]["bonuses"]}
    assert "always" in kinds.values() and "conditional" in kinds.values()


def testStatSheetMatchesCalculator(gameData):
    sheet = buildStatSheet(gameData, "Haze", 10, ["Extra Health"])
    health = sheet["headline"][0]
    assert (health["key"], health["total"], health["label"]) == ("EMaxHealth", 1310.9, "estimated")  # 1220 + 9% of 1010
    assert [c["value"] for c in health["contributions"]] == [695, 315, 210, 90.9]
    assert sheet["totalCost"] == 800
    assert sheet["soulsForLevel"] == gameData.hero("Haze").levelInfo["10"].requiredGold


def testHeadlineAlwaysHasFourTiles(gameData):
    # Level 1, no items: spirit power and weapon damage have no sources yet.
    headline = buildStatSheet(gameData, "Haze", 1, [])["headline"]
    assert len(headline) == 4
    empty = [row for row in headline if row["label"] is None]
    assert all(row["total"] == 0 for row in empty)


# ---- the server


def testServerGivesThePage(serverUrl):
    status, contentType, body = getUrl(serverUrl + "/")
    assert status == 200 and "text/html" in contentType
    assert b"Soulforge" in body


def testServerGivesStats(serverUrl):
    status, contentType, body = getUrl(serverUrl + "/api/stats?hero=Haze&level=10&item=Extra%20Health")
    assert status == 200 and "application/json" in contentType
    assert json.loads(body)["headline"][0]["total"] == 1310.9


def testServerGivesTheDuel(serverUrl):
    _, _, body = getUrl(serverUrl + "/api/stats?hero=Haze&vsHero=Abrams&vsLevel=5&vsItem=Extra%20Health")
    assert json.loads(body)["duel"]["opponent"]["items"] == ["Extra Health"]


@pytest.mark.parametrize(
    "query",
    ["hero=Nobody", "hero=Haze&level=99", "hero=Haze&level=abc", "hero=Haze&item=Not%20An%20Item",
     "hero=Haze&item=Extra%20Health&item=Extra%20Health", "hero=Haze&vsHero=Nobody", "hero=Haze&vsHero=Abrams&vsLevel=abc",
     "hero=Haze&on=Improved%20Spirit:%20BonusHealth"],
)
def testServerExplainsBadRequests(serverUrl, query):
    status, _, body = getUrl(serverUrl + "/api/stats?" + query)
    assert status == 400
    assert json.loads(body)["error"]


def testServerDoesNotServeFilesOutsideWebFolder(serverUrl):
    status, _, body = getUrl(serverUrl + "/../pyproject.toml")
    assert b"[project]" not in body


def testStatSheetHasTheGun(gameData):
    sheet = buildStatSheet(gameData, "Haze", 1, [])
    assert sheet["gun"]["name"] == "Censure & Penance"
    keys = [row["key"] for row in sheet["gun"]["rows"]]
    assert keys[0] == "damagePerSecond"
    assert "bulletsPerShot" not in keys  # hidden when a gun fires one bullet per shot
    dps = next(row for row in sheet["headline"] if row["key"] == "damagePerSecond")
    assert dps["name"] == "Gun DPS"
    assert dps["total"] == pytest.approx(5.26 / 0.105, abs=1e-3)
    assert dps["formula"]


def testGunRowsCarryLabelsToThePage(gameData):
    sheet = buildStatSheet(gameData, "Haze", 10, ["Rapid Rounds"])
    rows = {row["key"]: row for row in sheet["gun"]["rows"]}
    assert rows["shotsPerSecond"]["label"] == "estimated"
    assert rows["reloadTime"]["label"] == "extracted"
    assert "MODIFIER_VALUE_BASE_BULLET_DAMAGE_FROM_LEVEL" not in [row["key"] for row in sheet["others"]]
    assert [row["key"] for row in sheet["headline"]][2] == "damagePerSecond"


def testDuelShowsBothTimesToKill(gameData):
    sheet = buildStatSheet(gameData, "Haze", 1, [], opponent=("Abrams", 1, ["Bullet Resilience"]))
    duel = sheet["duel"]
    assert duel["opponent"] == {"hero": "Abrams", "level": 1, "items": ["Bullet Resilience"]}
    assert [row["name"] for row in duel["rows"]] == ["You kill Abrams", "Abrams kills you"]
    assert all(row["total"] > 0 and row["label"] == "estimated" for row in duel["rows"])
    assert buildStatSheet(gameData, "Haze", 1, [])["duel"] is None


def testSwitchedOnBonusesReachThePageAndTheDuel(gameData):
    on = ["Improved Spirit: BonusHealth"]
    sheet = buildStatSheet(gameData, "Haze", 1, ["Improved Spirit"], switchedOn=on)
    assert sheet["headline"][0]["total"] == 695 + 75
    assert next(s for s in sheet["skipped"] if s["id"] == on[0])["switchedOn"] is True
    # The opponent's switched-on bonuses count too: more health, longer to kill.
    plain = buildStatSheet(gameData, "Haze", 1, [], opponent=("Abrams", 1, ["Improved Spirit"]))
    boosted = buildStatSheet(gameData, "Haze", 1, [], opponent=("Abrams", 1, ["Improved Spirit"], on))
    assert boosted["duel"]["rows"][0]["total"] > plain["duel"]["rows"][0]["total"]


def testServerCountsSwitchedOnBonuses(serverUrl):
    _, _, body = getUrl(serverUrl + "/api/stats?hero=Haze&item=Improved%20Spirit&on=Improved%20Spirit:%20BonusHealth")
    assert json.loads(body)["headline"][0]["total"] == 770


def testServerUsesDistanceAndHeadshots(serverUrl):
    duel = serverUrl + "/api/stats?hero=Haze&vsHero=Drifter"
    near = json.loads(getUrl(duel)[2])["duel"]
    far = json.loads(getUrl(duel + "&distance=40&headshots=50")[2])["duel"]
    assert "damage left at 40 m" in far["rows"][0]["formula"] and "50% headshots" in far["rows"][0]["formula"]
    assert near["notes"] == []
    assert len(far["notes"]) == 1 and far["notes"][0].startswith("Drifter's bullets")  # reach about 27 m
    assert getUrl(duel + "&headshots=500")[0] == 400
