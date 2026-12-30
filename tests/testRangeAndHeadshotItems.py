"""Tests for range and headshot items in the duel, against the 2026-12-09 snapshot.

Haze level 1 (5.26 bullet damage, 0.105 s between shots, magazine 25, reload
2.35 s) shoots Abrams level 1 (760 health, no bullet resist). The souls spent on
each weapon item also add weapon damage: 800 -> 9%, 3,200 -> 18%.
"""

import pytest

from soulforge.gunStats import calculateGun, timeToKill
from soulforge.statCalculator import calculateStats
from soulforge.webApi import buildStatSheet


def kill(gameData, *items, target=(), switchedOn=None, **settings):
    gun = calculateGun(gameData, calculateStats(gameData, "Haze", 1, list(items), switchedOn))
    return timeToKill(gun, calculateStats(gameData, "Abrams", 1, list(target)), **settings)


def testCloseRangeCountsUpToItsListedRange(gameData):
    # Point Blank +50% within 15 m, +18% for its souls: 5.26 x 1.68 = 8.8368 -> 87 shots, 3 reloads.
    close = kill(gameData, "Point Blank")
    assert close.value == pytest.approx(86 * 0.105 + 3 * 2.35)
    assert "+50% weapon damage within 15 m" in close.formula
    assert "+50%" in kill(gameData, "Point Blank", distance=15).formula
    assert "+50%" not in kill(gameData, "Point Blank", distance=16).formula


def testLongRangeCountsOnlyBeyondItsListedRange(gameData):
    # Sharpshooter +10% always, +18% for its souls, +60% beyond 15 m: 5.26 x 1.88 = 9.8888 -> 77 shots.
    assert "+60%" not in kill(gameData, "Sharpshooter", distance=15).formula
    far = kill(gameData, "Sharpshooter", distance=16)
    assert far.formula.startswith("77 shots of 9.889 damage")
    assert far.value == pytest.approx(76 * 0.105 + 3 * 2.35)


def testFallOffRangeStretchesTheDropOff(gameData):
    # Sharpshooter +18%: drop-off 787..1811 becomes 928.66..2136.98 units. 33 m = 1299.21 units.
    left = 1 - 0.9 * (1299.21 - 928.66) / (2136.98 - 928.66)
    formula = kill(gameData, "Sharpshooter", distance=33).formula
    assert f"shots of {5.26 * 1.88 * left:.4g} damage" in formula
    assert "72% damage left at 33 m with +18% fall-off range" in formula


def testTickingTheBonusDoesNotCountItTwice(gameData):
    ticked = kill(gameData, "Point Blank", switchedOn=["Point Blank: CloseRangeBonusWeaponPower"])
    assert ticked == kill(gameData, "Point Blank")


def testHeadshotBonusLandsOncePerCooldown(gameData):
    # Every 4th shot is a headshot; average shot 5.26 x 1.09 x (1 + 0.65 x 25%) = 6.6651.
    # Bonus lands on shot 4 (0.3 s) and 52 (10.1 s), next ready at 19.1 s: 101 x 6.6651 + 2 x 45 = 763 >= 760.
    ttk = kill(gameData, "Headshot Booster", headshots=25)
    assert ttk.formula.startswith("101 shots of 6.665 damage")
    assert "+ 2 x 45 from Headshot Booster for 760 health" in ttk.formula
    assert ttk.value == pytest.approx(100 * 0.105 + 4 * 2.35)


def testHeadshotBonusIsCutByBulletResistAndNeedsHeadshots(gameData):
    # Bullet Resilience: 35% resist -> 45 x 0.65 = 29.25.
    assert "x 29.25 from" in kill(gameData, "Headshot Booster", target=["Bullet Resilience"], headshots=50).formula
    assert "Headshot Booster" not in kill(gameData, "Headshot Booster").formula


def testOpponentsItemsCountInTheWebDuel(gameData):
    duel = buildStatSheet(gameData, "Haze", 1, [], ("Abrams", 1, ["Close Quarters"]))["duel"]
    assert "+20% weapon damage within 15 m" in duel["rows"][1]["formula"]
    assert "weapon damage within" not in duel["rows"][0]["formula"]


def testRangeBonusCountsBulletDamageFromSpiritPower(gameData):
    # Grey Talon's 17 spirit power adds 0.08 x 17 = 1.36 bullet damage, and Point Blank's % applies to that too.
    gun = calculateGun(gameData, calculateStats(gameData, "Grey Talon", 1, ["Extra Spirit", "Point Blank"]))
    ttk = timeToKill(gun, calculateStats(gameData, "Abrams"))
    base = gun.weapon.bulletDamage + 1.36
    perShot = base * (1 + 0.18 + 0.5) * gun.get("bulletsPerShot")
    assert f"shots of {perShot:.4g} damage" in ttk.formula
