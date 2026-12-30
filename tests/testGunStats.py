"""Tests for gun stats and DPS, against the real 2026-12-09 snapshot (build 6899).

Haze's gun, Censure & Penance (extracted): bullet damage 5.26, 0.105 s
between shots, magazine 25, reload 2.35 s, +0.143 bullet damage per level-up.
"""

import pytest

from soulforge.gunStats import calculateGun, damageAtDistance, timeToKill
from soulforge.statCalculator import calculateStats


def gunFor(gameData, hero, level=1, items=()):
    return calculateGun(gameData, calculateStats(gameData, hero, level, list(items)))


def testEveryHerosBaseGunMatchesTheDataSource(gameData):
    # With no levels or items, our maths must give the data source's own figures.
    for hero in gameData.heroes.values():
        gun = gunFor(gameData, hero.name)
        info = gameData.heroGun(hero).weaponInfo
        assert gun.get("shotsPerSecond") == pytest.approx(info.shotsPerSecond), hero.name
        assert gun.get("damagePerSecond") == pytest.approx(info.damagePerSecond), hero.name
        assert gun.get("damagePerMagazine") == pytest.approx(info.damagePerMagazine), hero.name
        # One-bullet-at-a-time reloads use our own rule, so only that line may be estimated.
        estimated = [key for key, stat in gun.stats.items() if stat.label == "estimated"]
        assert estimated == (["reloadTime"] if info.reloadSingleBullets else []), hero.name


def testHazeBaseGun(gameData):
    gun = gunFor(gameData, "Haze")
    assert gun.gunName == "Censure & Penance"
    assert gun.get("bulletDamage") == 5.26
    assert gun.get("shotsPerSecond") == pytest.approx(1 / 0.105)
    assert gun.get("damagePerSecond") == pytest.approx(5.26 / 0.105)
    assert gun.get("magazine") == 25
    assert gun.get("reloadTime") == 2.35


def testLevelsAndItemsChangeTheGun(gameData):
    # Level 10 = 9 level-ups. Extended Magazine: +8% weapon damage, +30% ammo. Rapid Rounds: +9% fire rate.
    # Both are weapon items: 1,600 souls spent gives another +12% weapon damage.
    # 9 level-ups also give Haze 9 x 0.5 = 4.5 spirit power, worth 0.5 x 4.5 = 2.25 bullets.
    gun = gunFor(gameData, "Haze", 10, ["Extended Magazine", "Rapid Rounds"])
    bullet = (5.26 + 0.143 * 9) * 1.20
    shots = (1 / 0.105) * 1.09
    assert gun.get("bulletDamage") == pytest.approx(bullet)
    assert gun.get("shotsPerSecond") == pytest.approx(shots)
    assert gun.get("damagePerSecond") == pytest.approx(bullet * shots)
    assert gun.get("magazine") == pytest.approx((25 + 2.25) * 1.3)
    assert gun.stats["damagePerSecond"].label == "estimated"
    assert gun.stats["reloadTime"].label == "extracted"


def testFormulaShowsTheRealNumbers(gameData):
    # 8% from the item + 9% for spending 800 souls on weapon items.
    formula = gunFor(gameData, "Haze", 10, ["Extended Magazine"]).stats["bulletDamage"].formula
    assert formula == "(5.26 base + 1.287 from levels) x (1 + 17% weapon damage)"


def testShotgunCountsEveryPellet(gameData):
    # Abrams fires several bullets per shot; DPS must count all of them.
    gun = gunFor(gameData, "Abrams")
    pellets = gameData.heroGun(gameData.hero("Abrams")).weaponInfo.bullets
    assert pellets > 1
    assert gun.get("damagePerSecond") == pytest.approx(
        gun.get("bulletDamage") * pellets * gun.get("shotsPerSecond")
    )


def testOneBulletReloadFillsTheWholeMagazine(gameData):
    # Abrams: 0.705 s to start, then 0.3525 s per shell, 9 shells. Extended Magazine (+30%) -> 11 whole shells.
    assert gunFor(gameData, "Abrams").get("reloadTime") == pytest.approx(0.705 + 9 * 0.3525)
    assert gunFor(gameData, "Abrams", 1, ["Extended Magazine"]).get("reloadTime") == pytest.approx(0.705 + 11 * 0.3525)
    # Silver: 0.5 s to start, then 0.3 s per bullet, 7 bullets.
    assert gunFor(gameData, "Silver").get("reloadTime") == pytest.approx(0.5 + 7 * 0.3)


def testSpecialGunsGetANote(gameData):
    assert any("one bullet at a time" in note for note in gunFor(gameData, "Abrams").notes)
    assert any("speeds up" in note for note in gunFor(gameData, "McGinnis").notes)
    assert gunFor(gameData, "Haze").notes == []


def testTimeToKillCountsShotsAndReloads(gameData):
    # Haze level 1 vs Abrams level 1 (760 health, no bullet resist):
    # 760 / 5.26 = 145 shots; magazines of 25 -> 6 magazines, 5 reloads of 2.35 s.
    ttk = timeToKill(gunFor(gameData, "Haze"), calculateStats(gameData, "Abrams"))
    assert ttk.value == pytest.approx(144 / (1 / 0.105) + 5 * 2.35)
    assert ttk.label == "estimated"


def testBulletResistSlowsTheKill(gameData):
    # Bullet Resilience: +35% bullet resist, so each shot does 65% damage.
    # Its 3,200 souls also give 20% of 760 base health: 912 / 3.419 = 267 shots.
    haze = gunFor(gameData, "Haze")
    plain = timeToKill(haze, calculateStats(gameData, "Abrams"))
    tough = timeToKill(haze, calculateStats(gameData, "Abrams", 1, ["Bullet Resilience"]))
    assert tough.formula.startswith("267 shots of 3.419 damage (35% bullet resist)")
    assert tough.value > plain.value


def testOneShotKillTakesNoTime(gameData):
    # The first (and only) shot is fired at 0 s, even against a target with no health.
    haze = gunFor(gameData, "Haze")
    sheet = calculateStats(gameData, "Abrams")
    tiny = sheet.model_copy(update={"stats": {}})  # no health, no resist
    assert timeToKill(haze, tiny).value == 0


def testDamageDropsWithDistance(gameData):
    # Haze: full damage up to 787 units (20 m), 10% left from 1811 units (46 m).
    haze = gameData.heroGun(gameData.hero("Haze")).weaponInfo
    assert damageAtDistance(haze, 0) == damageAtDistance(haze, 787 / 39.37) == 1
    assert damageAtDistance(haze, 1299 / 39.37) == pytest.approx(0.55)  # halfway
    assert damageAtDistance(haze, 1811 / 39.37) == pytest.approx(0.1)
    assert damageAtDistance(haze, 500) == pytest.approx(0.1)


def testEveryGunsDropOffIsAStraightLine(gameData):
    # Our straight line is only right for a curve setting of 0.5. If this fails, revisit damageAtDistance.
    for hero in gameData.heroes.values():
        assert gameData.heroGun(hero).weaponInfo.damageFalloffBias == 0.5, hero.name


def testDistanceAndHeadshotsChangeTheKill(gameData):
    haze, abrams = gunFor(gameData, "Haze"), calculateStats(gameData, "Abrams")
    far = timeToKill(haze, abrams, distance=100)  # 10% of 5.26 -> 760 / 0.526 = 1445 shots
    assert far.formula.startswith("1445 shots of 0.526 damage (0% bullet resist, 10% damage left at 100 m)")
    heads = timeToKill(haze, abrams, headshots=100)  # 5.26 x 1.65 = 8.679 -> 88 shots
    assert heads.formula.startswith("88 shots of 8.679 damage (0% bullet resist, 100% headshots at x1.65)")


def testHeadshotsNeverHurtLessThanBodyShots(gameData):
    # Seven takes only 0.45 of the extra headshot damage: 1 + 0.65 x 0.45 = 1.2925.
    haze, seven = gunFor(gameData, "Haze"), calculateStats(gameData, "Seven")
    assert "x1.292" in timeToKill(haze, seven, headshots=50).formula
    assert timeToKill(haze, seven, headshots=50).value < timeToKill(haze, seven).value


@pytest.mark.parametrize("bad", [{"distance": -1}, {"headshots": 101}, {"headshots": float("nan")}])
def testImpossibleDuelSettingsAreRefused(gameData, bad):
    with pytest.raises(ValueError, match="must be between"):
        timeToKill(gunFor(gameData, "Haze"), calculateStats(gameData, "Abrams"), **bad)
