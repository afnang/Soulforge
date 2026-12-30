"""Tests for hero stats that grow with spirit power, against the real 2026-12-09 snapshot.

Spirit power used below: level 10 = 9 level-ups (0.5 each for Haze, 1.1 each
for the others here), and Extra Spirit gives +10,
plus 7 for the 800 souls it costs.
"""

import pytest

from soulforge.gunStats import calculateGun, timeToKill
from soulforge.statCalculator import calculateStats
from soulforge.webApi import buildStatSheet

BULLET_RESIST = "MODIFIER_VALUE_BULLET_ARMOR_DAMAGE_RESIST"
SPIRIT_RESIST = "MODIFIER_VALUE_TECH_RESIST"
FIRE_RATE = "MODIFIER_VALUE_FIRE_RATE"


def testEveryScalingStatIsOneWeKnow(gameData):
    # If new data adds another kind, decide which line it belongs on before trusting it.
    known = {
        "EBulletDamage", "EClipSize", "EFireRate", "ERoundsPerSecond", "EMaxMoveSpeed", "ESprintSpeed",
        "EBaseHealthRegen", "EHeavyMeleeDamage", "EBulletArmorDamageReduction", "ETechArmorDamageReduction",
    }
    for hero in gameData.heroes.values():
        assert set(hero.scalingStats) <= known, hero.name
        assert all(s.scalingStat == "ETechPower" for s in hero.scalingStats.values()), hero.name


def testHazeMagazineGrows(gameData):
    # 4.5 + 10 + 7 = 21.5 spirit power -> 0.5 x 21.5 = 10.75 bullets, added before the +30% ammo.
    sheet = calculateStats(gameData, "Haze", 10, ["Extended Magazine", "Extra Spirit"])
    line = sheet.stats["EClipSize"]
    assert line.total == pytest.approx(10.75)
    assert line.label == "estimated"
    assert "0.5 x 21.5 spirit power" in line.contributions[0].source
    magazine = calculateGun(gameData, sheet).stats["magazine"]
    assert magazine.value == pytest.approx((25 + 10.75) * 1.3)
    assert magazine.formula == "(25 base + 10.75 from spirit power) x (1 + 30% ammo)"
    assert line.contributions[0] in magazine.inputs


def testBulletDamageGrowsBeforeWeaponDamage(gameData):
    # Grey Talon, level 1, Extra Spirit: 0.08 x 17 = 1.36 bullet damage,
    # then +17% weapon damage (8% from the item, 9% for 800 souls).
    gun = calculateGun(gameData, calculateStats(gameData, "Grey Talon", 1, ["Extra Spirit", "Extended Magazine"]))
    base = gameData.heroGun(gameData.hero("Grey Talon")).weaponInfo.bulletDamage
    assert gun.get("bulletDamage") == pytest.approx((base + 1.36) * 1.17)
    assert gun.stats["bulletDamage"].formula == f"({base:g} base + 1.36 from spirit power) x (1 + 17% weapon damage)"


def testWardenFireRateIsCountedOnce(gameData):
    # 9.9 + 10 + 7 = 26.9 spirit power -> 0.21 x 26.9 = 5.649% fire rate. The flat 0.008 is the same bonus again.
    sheet = calculateStats(gameData, "Warden", 10, ["Extra Spirit"])
    assert sheet.get(FIRE_RATE) == pytest.approx(5.649)
    assert "ERoundsPerSecond" not in sheet.stats
    baseRate = gameData.heroGun(gameData.hero("Warden")).weaponInfo.shotsPerSecond
    assert calculateGun(gameData, sheet).get("shotsPerSecond") == pytest.approx(baseRate * 1.05649)
    assert 0.008 / baseRate * 100 == pytest.approx(0.21)  # why we only count one


def testVenatorResistReachesTheDuel(gameData):
    # 26.9 spirit power x 0.12178 = 3.275882% of each resist, on the same lines as item resist (+35%).
    sheet = calculateStats(gameData, "Venator", 10, ["Extra Spirit", "Bullet Resilience"])
    assert sheet.get(BULLET_RESIST) == pytest.approx(38.275882)
    assert sheet.get(SPIRIT_RESIST) == pytest.approx(3.275882)
    assert not {"EBulletArmorDamageReduction", "ETechArmorDamageReduction"} & set(sheet.stats)
    haze = calculateGun(gameData, calculateStats(gameData, "Haze"))
    assert "38.2759% bullet resist" in timeToKill(haze, sheet).formula


def testStartingResistSharesTheLine(gameData):
    # Baba starts with 8% spirit resist and -4% bullet resist; 17 spirit power adds 0.02 x 17 = 0.34%.
    sheet = calculateStats(gameData, "Baba", 1, ["Extra Spirit"])
    assert sheet.get(SPIRIT_RESIST) == pytest.approx(8.34)
    assert sheet.get(BULLET_RESIST) == -4


@pytest.mark.parametrize(
    "hero, stat, scale",
    [("Wraith", "ESprintSpeed", 0.05), ("Vyper", "EMaxMoveSpeed", 0.0138),
     ("Victor", "EBaseHealthRegen", 0.08), ("Paige", "EHeavyMeleeDamage", 0.45)],
)
def testPlainStatsGrow(gameData, hero, stat, scale):
    plain = calculateStats(gameData, hero)
    boosted = calculateStats(gameData, hero, 1, ["Extra Spirit"])
    assert plain.stats[stat].label == "extracted"  # no spirit power yet, so nothing is added
    assert boosted.get(stat) == pytest.approx(plain.get(stat) + scale * 17)


def testGunBonusesAreNotShownTwiceOnThePage(gameData):
    for hero in ("Haze", "Grey Talon"):
        sheet = buildStatSheet(gameData, hero, 10, [])
        assert not {"EClipSize", "EBulletDamage"} & {row["key"] for row in sheet["others"]}
