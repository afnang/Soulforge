"""Tests for gun stats and DPS, against the real 2026-12-09 snapshot (build 6899).

Haze's gun, Censure & Penance (extracted): bullet damage 5.26, 0.105 s
between shots, magazine 25, reload 2.35 s, +0.143 bullet damage per level-up.
"""

import pytest

from soulforge.gunStats import calculateGun, timeToKill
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
        assert all(stat.label == "extracted" for stat in gun.stats.values()), hero.name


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
    gun = gunFor(gameData, "Haze", 10, ["Extended Magazine", "Rapid Rounds"])
    bullet = (5.26 + 0.143 * 9) * 1.08
    shots = (1 / 0.105) * 1.09
    assert gun.get("bulletDamage") == pytest.approx(bullet)
    assert gun.get("shotsPerSecond") == pytest.approx(shots)
    assert gun.get("damagePerSecond") == pytest.approx(bullet * shots)
    assert gun.get("magazine") == pytest.approx(25 * 1.3)
    assert gun.stats["damagePerSecond"].label == "estimated"
    assert gun.stats["reloadTime"].label == "extracted"


def testFormulaShowsTheRealNumbers(gameData):
    formula = gunFor(gameData, "Haze", 10, ["Extended Magazine"]).stats["bulletDamage"].formula
    assert formula == "(5.26 base + 1.287 from levels) x (1 + 8% weapon damage)"


def testShotgunCountsEveryPellet(gameData):
    # Abrams fires several bullets per shot; DPS must count all of them.
    gun = gunFor(gameData, "Abrams")
    pellets = gameData.heroGun(gameData.hero("Abrams")).weaponInfo.bullets
    assert pellets > 1
    assert gun.get("damagePerSecond") == pytest.approx(
        gun.get("bulletDamage") * pellets * gun.get("shotsPerSecond")
    )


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
    haze = gunFor(gameData, "Haze")
    plain = timeToKill(haze, calculateStats(gameData, "Abrams"))
    tough = timeToKill(haze, calculateStats(gameData, "Abrams", 1, ["Bullet Resilience"]))
    assert tough.formula.startswith("223 shots of 3.419 damage (35% bullet resist)")
    assert tough.value > plain.value


def testOneShotKillTakesNoTime(gameData):
    # The first (and only) shot is fired at 0 s, even against a target with no health.
    haze = gunFor(gameData, "Haze")
    sheet = calculateStats(gameData, "Abrams")
    tiny = sheet.model_copy(update={"stats": {}})  # no health, no resist
    assert timeToKill(haze, tiny).value == 0
