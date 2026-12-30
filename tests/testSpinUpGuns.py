"""Tests for guns that speed up while firing, against the real 2026-12-09 snapshot.

Extracted: McGinnis 6.32 bullet damage, 0.21 s between shots, 0.084 s at full speed.
Victor 12.48 bullet damage, 0.198 s between shots, 0.171 s at full speed.
"""

import pytest

from soulforge.gunStats import calculateGun, timeToKill
from soulforge.statCalculator import calculateStats
from soulforge.webApi import buildStatSheet


def gunFor(gameData, hero, level=1, items=()):
    return calculateGun(gameData, calculateStats(gameData, hero, level, list(items)))


@pytest.mark.parametrize(
    ("hero", "shots", "damage"),
    [("McGinnis", 11.9048, 75.2381), ("Victor", 5.8480, 72.9825)],  # 1 / 0.084, 6.32 / 0.084; 1 / 0.171, 12.48 / 0.171
)
def testFullSpeedNumbers(gameData, hero, shots, damage):
    gun = gunFor(gameData, hero)
    assert gun.get("shotsPerSecondFullSpeed") == pytest.approx(shots, abs=1e-4)
    assert gun.get("damagePerSecondFullSpeed") == pytest.approx(damage, abs=1e-4)
    assert gun.stats["shotsPerSecondFullSpeed"].label == "extracted"
    assert gun.stats["damagePerSecondFullSpeed"].label == "extracted"


def testOnlySpinUpGunsGetFullSpeedNumbers(gameData):
    spinning = set()
    for hero in gameData.heroes.values():
        if "shotsPerSecondFullSpeed" in gunFor(gameData, hero.name).stats:
            spinning.add(hero.name)
            # Our full speed sum ignores bursts. If this fails, revisit it.
            assert (gameData.heroGun(hero).weaponInfo.burstShotCount or 1) == 1, hero.name
    assert spinning == {"McGinnis", "Victor"}


def testBuildChangesFullSpeedToo(gameData):
    # Rapid Rounds: +9% fire rate. Extended Magazine: +8% weapon damage, and 1,600 souls add 12%.
    gun = gunFor(gameData, "McGinnis", 1, ["Rapid Rounds", "Extended Magazine"])
    shots = 1 / 0.084 * 1.09
    assert gun.get("shotsPerSecondFullSpeed") == pytest.approx(shots)
    assert gun.get("damagePerSecondFullSpeed") == pytest.approx(6.32 * 1.20 * shots)
    assert gun.stats["shotsPerSecondFullSpeed"].formula == "(1 / 0.084 s) x (1 + 9% fire rate)"
    assert gun.stats["shotsPerSecondFullSpeed"].label == "estimated"
    # Level-ups raise bullet damage, not speed.
    levelled = gunFor(gameData, "McGinnis", 10)
    assert levelled.get("damagePerSecondFullSpeed") == pytest.approx(levelled.get("bulletDamage") / 0.084)
    assert levelled.stats["shotsPerSecondFullSpeed"].label == "extracted"
    assert levelled.stats["damagePerSecondFullSpeed"].label == "estimated"


def testDuelStillUsesTheStartingSpeed(gameData):
    # Haze has 695 health: 695 / 6.32 = 110 shots, magazine 66 -> 1 reload of 3.29 s.
    kill = timeToKill(gunFor(gameData, "McGinnis"), calculateStats(gameData, "Haze"))
    assert kill.value == pytest.approx(109 * 0.21 + 3.29)


def testThePageShowsFullSpeedAndTheDuelWarns(gameData):
    sheet = buildStatSheet(gameData, "McGinnis", 1, [], opponent=("Haze", 1, []))
    names = [row["name"] for row in sheet["gun"]["rows"]]
    assert "Shots per second at full speed" in names and "Damage per second at full speed" in names
    duel = sheet["duel"]
    assert len(duel["notes"]) == 1 and duel["notes"][0].startswith("Your gun: This gun speeds up")
    assert duel["mayNotReach"] is False  # so the page doesn't say "only if every bullet reaches"

    theirs = buildStatSheet(gameData, "Haze", 1, [], opponent=("Victor", 1, []))["duel"]
    assert len(theirs["notes"]) == 1 and theirs["notes"][0].startswith("Victor's gun:")
    far = buildStatSheet(gameData, "Haze", 1, [], opponent=("Drifter", 1, []), distance=40)["duel"]
    assert far["mayNotReach"] is True and len(far["notes"]) == 1
