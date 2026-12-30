"""Tests for range and headshot items in the duel, against the 2026-12-09 snapshot.

Haze level 1 (5.26 bullet damage, 0.105 s between shots, magazine 25, reload
2.35 s) shoots Abrams level 1 (760 health, no bullet resist).
"""

import pytest

from soulforge.gunStats import calculateGun, timeToKill
from soulforge.statCalculator import calculateStats
from soulforge.webApi import buildStatSheet


def kill(gameData, *items, target=(), switchedOn=None, **settings):
    gun = calculateGun(gameData, calculateStats(gameData, "Haze", 1, list(items), switchedOn))
    return timeToKill(gun, calculateStats(gameData, "Abrams", 1, list(target)), **settings)


def testCloseRangeCountsUpToItsListedRange(gameData):
    # Point Blank +50% within 15 m: 5.26 x 1.5 = 7.89 -> 97 shots, 3 reloads.
    close = kill(gameData, "Point Blank")
    assert close.value == pytest.approx(96 * 0.105 + 3 * 2.35)
    assert "+50% weapon damage within 15 m" in close.formula
    assert "+50%" in kill(gameData, "Point Blank", distance=15).formula
    assert kill(gameData, "Point Blank", distance=16).value == kill(gameData, distance=16).value


def testLongRangeCountsOnlyBeyondItsListedRange(gameData):
    # Sharpshooter +10% always, +60% beyond 15 m: percents are summed, 5.26 x 1.7 = 8.942 -> 85 shots.
    assert "+60%" not in kill(gameData, "Sharpshooter", distance=15).formula
    far = kill(gameData, "Sharpshooter", distance=16)
    assert far.formula.startswith("85 shots of 8.942 damage")
    assert far.value == pytest.approx(84 * 0.105 + 3 * 2.35)


def testFallOffRangeStretchesTheDropOff(gameData):
    # Sharpshooter +18%: drop-off 787..1811 becomes 928.66..2136.98 units. 33 m = 1299.21 units.
    left = 1 - 0.9 * (1299.21 - 928.66) / (2136.98 - 928.66)
    formula = kill(gameData, "Sharpshooter", distance=33).formula
    assert f"shots of {5.26 * 1.7 * left:.4g} damage" in formula
    assert "72% damage left at 33 m with +18% fall-off range" in formula


def testTickingTheBonusDoesNotCountItTwice(gameData):
    ticked = kill(gameData, "Point Blank", switchedOn=["Point Blank: CloseRangeBonusWeaponPower"])
    assert ticked == kill(gameData, "Point Blank")


def testHeadshotBonusLandsOncePerCooldown(gameData):
    # Every 4th shot is a headshot; average shot 5.26 x (1 + 0.65 x 25%) = 6.11475.
    # Bonus lands on shot 4 (0.3 s), 52 (10.1 s) and 104 (20.2 s): 104 x 6.11475 + 3 x 45 = 771 >= 760.
    ttk = kill(gameData, "Headshot Booster", headshots=25)
    assert ttk.formula.startswith("104 shots of 6.115 damage")
    assert "+ 3 x 45 from Headshot Booster for 760 health" in ttk.formula
    assert ttk.value == pytest.approx(103 * 0.105 + 4 * 2.35)


def testHeadshotBonusIsCutByBulletResistAndNeedsHeadshots(gameData):
    # Bullet Resilience: 35% resist -> 45 x 0.65 = 29.25.
    assert "x 29.25 from" in kill(gameData, "Headshot Booster", target=["Bullet Resilience"], headshots=50).formula
    assert kill(gameData, "Headshot Booster") == kill(gameData)


def testOpponentsItemsCountInTheWebDuel(gameData):
    duel = buildStatSheet(gameData, "Haze", 1, [], ("Abrams", 1, ["Close Quarters"]))["duel"]
    assert "+20% weapon damage within 15 m" in duel["rows"][1]["formula"]
    assert "weapon damage within" not in duel["rows"][0]["formula"]
