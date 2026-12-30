"""Tests for the build finder: is the answer really the best, and does it follow the rules?

Uses the real 2026-12-09 snapshot (game build 6899).
"""

import json
import random
import threading
import urllib.error
import urllib.request

import pytest

from soulforge.buildFinder import BONUS_ORDER, _Score, findBestBuild, partsOf
from soulforge.gunStats import calculateGun
from soulforge.statCalculator import calculateStats, spendingBonus
from soulforge.webServer import makeServer


def realDamage(gameData, hero, level, names):
    return calculateGun(gameData, calculateStats(gameData, hero, level, names)).get("damagePerSecond")


def quickStats(gameData, hero, names):
    """The four bonus totals of a build, added up by hand."""
    items = [gameData.shopItem(name) for name in names]
    stats = [
        sum(p.number for i in items for p in i.statBonuses().values() if p.bonusKind == "always" and p.providedPropertyType == bonus)
        for bonus in BONUS_ORDER
    ]
    for place, category in ((0, "weapon"), (2, "spirit")):
        spent = sum(i.cost for i in items if i.itemSlotType == category)
        stats[place] += spendingBonus(gameData.hero(hero), category, spent)
    return tuple(stats)


def testQuickScoreMatchesTheCalculatorForEveryHero(gameData):
    names = sorted(name for name, item in gameData.shopItems.items() if item.itemTier < 5)
    picker = random.Random(1)  # fixed seed: the same builds every run
    for hero in gameData.heroes:
        for level in (1, 20):
            score = _Score(gameData, hero, level)
            for size in (0, 3, 12, 30):
                build = picker.sample(names, size)
                if size == 12 and "Boundless Spirit" not in build:
                    build.append("Boundless Spirit")
                assert score(quickStats(gameData, hero, build)) == pytest.approx(realDamage(gameData, hero, level, build))


def bruteForce(gameData, hero, level, budget):
    """Tries every allowed build made of tier 1-4 items, scored by the real calculator.

    Items with no always-on damage or spirit bonus only matter for what they cost,
    so we only keep as many of each kind as the budget could buy."""
    pool, plain = [], {}
    for name, item in sorted(gameData.shopItems.items()):
        if item.itemTier == 5 or item.cost > budget:
            continue
        useful = any(p.bonusKind == "always" and p.providedPropertyType in BONUS_ORDER for p in item.statBonuses().values())
        kind = (item.itemSlotType, item.cost)
        if useful or plain.get(kind, 0) < budget // item.cost:
            pool.append(item)
            plain[kind] = plain.get(kind, 0) + (not useful)
    parts = {item.name: partsOf(gameData, item) for item in pool}
    best = (0.0, 0)

    def tryFrom(start, names, cost):
        nonlocal best
        best = max(best, (round(realDamage(gameData, hero, level, names), 9), -cost))
        for index in range(start, len(pool)):
            item = pool[index]
            if cost + item.cost <= budget and not any(n in parts[item.name] or item.name in parts[n] for n in names):
                tryFrom(index + 1, [*names, item.name], cost + item.cost)

    tryFrom(0, [], 0)
    return best


@pytest.mark.parametrize("hero", ["Haze", "Grey Talon", "Warden"])
def testMatchesBruteForce(gameData, hero):
    for budget in (800, 1600, 2400):
        best = findBestBuild(gameData, hero, 10, budget)
        damage, minusCost = bruteForce(gameData, hero, 10, budget)
        assert best.damagePerSecond.value == pytest.approx(damage)
        assert best.totalCost == -minusCost


def testMatchesBruteForceWhenPartsAreInAnotherCategory(gameData):
    """A shop cut down to a few items, so every build can be tried at big budgets too."""
    linked = ["Spirit Lifesteal", "Spiritual Overflow", "Leech", "Mystic Expansion", "Ballistic Enchantment", "Bullet Lifesteal"]
    others = sorted(name for name, item in gameData.shopItems.items() if item.itemTier < 5 and name not in linked)
    picker = random.Random(2)  # fixed seed: the same shops every run
    for hero in ("Grey Talon", "Warden", "Solomon", "Haze"):
        for budget in (6400, 12000, 20000):
            shop = linked + picker.sample(others, 4)
            small = gameData.model_copy(update={"shopItems": {name: gameData.shopItem(name) for name in shop}})
            best = findBestBuild(small, hero, 10, budget)
            damage, minusCost = bruteForce(small, hero, 10, budget)
            assert best.damagePerSecond.value == pytest.approx(damage)
            assert best.totalCost == -minusCost


@pytest.mark.parametrize("hero", ["Haze", "Grey Talon", "Vindicta", "Solomon", "Warden"])
def testNoSingleSwapBeatsABigBuild(gameData, hero):
    budget = 20000
    best = findBestBuild(gameData, hero, 20, budget)
    names = [name for name, item in gameData.shopItems.items() if item.itemTier < 5]
    for removed in [None, *best.items]:
        kept = [name for name in best.items if name != removed]
        cost = sum(gameData.shopItem(name).cost for name in kept)
        for added in names:
            item = gameData.shopItem(added)
            clash = any(n in partsOf(gameData, item) or added in partsOf(gameData, gameData.shopItem(n)) for n in kept)
            if added not in kept and not clash and cost + item.cost <= budget:
                assert realDamage(gameData, hero, 20, [*kept, added]) <= best.damagePerSecond.value + 1e-9


@pytest.mark.parametrize("hero", ["Haze", "Solomon"])
def testBuildFollowsTheRules(gameData, hero):
    best = findBestBuild(gameData, hero, 20, 50000)
    items = [gameData.shopItem(name) for name in best.items]
    assert best.totalCost == sum(i.cost for i in items) <= 50000
    assert all(i.itemTier < 5 for i in items)
    assert not any(partsOf(gameData, i) & set(best.items) for i in items)
    assert best.damagePerSecond.value == realDamage(gameData, hero, 20, best.items)
    assert best.damagePerSecond.label == "estimated"


def testPartsOfGoesAllTheWayDown(gameData):
    assert partsOf(gameData, gameData.shopItem("Boundless Spirit")) == {"Improved Spirit", "Extra Spirit"}


def testEqualBuildsGoByName(gameData):
    # High-Velocity Rounds gives the same 8% weapon damage for the same 800 souls.
    assert findBestBuild(gameData, "Haze", 1, 2400).items == ["Extended Magazine", "Swift Striker"]


# ---- the server


@pytest.fixture(scope="module")
def bestBuildUrl(gameData):
    server = makeServer(gameData, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/api/bestBuild?"
    server.shutdown()
    server.server_close()


def testServerGivesTheBestBuild(bestBuildUrl):
    with urllib.request.urlopen(bestBuildUrl + "hero=Haze&level=10&budget=9600", timeout=10) as response:
        best = json.loads(response.read())
    assert best["items"] and best["totalCost"] <= 9600 and best["damagePerSecond"] > 0
    assert best["label"] == "estimated" and best["limits"]


@pytest.mark.parametrize(
    "query",
    ["hero=Haze", "hero=Haze&budget=abc", "hero=Haze&budget=-800", "hero=Haze&budget=799", "hero=Haze&budget=100001",
     "hero=Nobody&budget=9600", "hero=Haze&level=99&budget=9600"],
)
def testServerExplainsBadRequests(bestBuildUrl, query):
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(bestBuildUrl + query, timeout=10)
    assert caught.value.code == 400
    assert json.loads(caught.value.read())["error"]
