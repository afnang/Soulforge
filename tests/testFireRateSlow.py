"""Tests for slowing the enemy's fire rate in the duel (real 2026-12-09 snapshot).

Haze vs Abrams, both level 1: 760 / 5.26 = 145 shots, so 144 gaps between
shots and 5 reloads of 2.35 s. Haze's base rate is 1 / 0.105 shots per second.
"""

import pytest

from soulforge import statCalculator
from soulforge.gunStats import calculateGun, timeToKill
from soulforge.statCalculator import calculateStats
from soulforge.webApi import buildStatSheet

SLOWS = {"Hunter's Aura": 15, "Rusted Barrel": 32, "Suppressor": 28, "Juggernaut": 40}


def slowIds(items):
    return [f"{name}: FireRateSlow" for name in items]


def hazeKills(gameData, slowItems, hazeItems=()):
    gun = calculateGun(gameData, calculateStats(gameData, "Haze", 1, list(hazeItems)))
    # Only the slows matter here: keep plain Abrams' health and resist.
    slows = calculateStats(gameData, "Abrams", 1, list(slowItems), slowIds(slowItems)).enemySlows
    target = calculateStats(gameData, "Abrams").model_copy(update={"enemySlows": slows})
    return timeToKill(gun, target)


def testTickedSlowsLeaveYourOwnStatsAlone(gameData):
    for name, value in SLOWS.items():
        off = calculateStats(gameData, "Haze", 1, [name])
        on = calculateStats(gameData, "Haze", 1, [name], slowIds([name]))
        assert on.stats == off.stats
        assert calculateGun(gameData, on) == calculateGun(gameData, off)
        assert off.enemySlows == []
        assert [c.value for c in on.enemySlows] == [value]
        assert next(s for s in on.skipped if s.id == slowIds([name])[0]).switchedOn


def testSlowMakesTheKillTakeLonger(gameData):
    ttk = hazeKills(gameData, ["Suppressor"])
    assert ttk.value == pytest.approx(144 * 0.105 / 0.72 + 5 * 2.35)  # 32.75 s, reloads unchanged
    assert "6.857 shots per second (after 28% fire rate slow)" in ttk.formula
    assert ttk.label == "estimated"
    assert any(c.source == "Suppressor - FireRateSlow (switched on)" and c.value == 28 for c in ttk.inputs)


def testSlowsAddUpAndComeOffTheFireRateBonus(gameData):
    # Rapid Rounds +9%, slows 28 + 15 = 43%: 1 + (9 - 43) / 100 = 0.66 of the base rate.
    ttk = hazeKills(gameData, ["Suppressor", "Hunter's Aura"], ["Rapid Rounds"])
    # Its 800 souls give +9% weapon damage: 760 / (5.26 x 1.09) = 133 shots.
    assert ttk.value == pytest.approx(132 * 0.105 / 0.66 + 5 * 2.35)


def testSlowThatStopsTheGunIsRefused(gameData):
    # 32 + 28 + 40 = 100%: no shots at all.
    with pytest.raises(ValueError, match="100% fire rate slow stops"):
        hazeKills(gameData, ["Rusted Barrel", "Suppressor", "Juggernaut"])


def testSlowsWorkBothWaysRoundInTheDuel(gameData):
    build, on = ["Suppressor"], slowIds(["Suppressor"])

    def times(mine, theirs):
        duel = buildStatSheet(gameData, "Haze", 1, build, opponent=("Abrams", 1, build, theirs), switchedOn=mine)["duel"]
        return [row["total"] for row in duel["rows"]]

    youKill, theyKill = times([], [])
    assert times(on, [])[0] == youKill and times(on, [])[1] > theyKill
    assert times([], on)[0] > youKill and times([], on)[1] == theyKill


def testOtherEnemyBonusesAreStillRefused(gameData, monkeypatch):
    # No such bonus exists in this patch, so pretend the slow is one.
    monkeypatch.setattr(statCalculator, "FIRE_RATE_SLOW", "something else")
    with pytest.raises(ValueError, match="can't count yet"):
        calculateStats(gameData, "Haze", 1, ["Suppressor"], slowIds(["Suppressor"]))
