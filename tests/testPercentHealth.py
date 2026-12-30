"""Percent bonuses that change another stat. Expected numbers are worked out by hand.

Haze at level 10: 695 starting health + 9 level-ups x 35 = 1010 base health.
"""

import pytest

from soulforge.statCalculator import baseHealth, calculateStats

PERCENTS = {
    "MODIFIER_VALUE_BASE_HEALTH_PERCENT",
    "MODIFIER_VALUE_HEALTH_MAX_PERCENT",
    "MODIFIER_VALUE_TECH_POWER_PERCENT",
    "MODIFIER_VALUE_STAMINA_REGEN_PER_SECOND_PERCENTAGE",
}


def percentLines(sheet, stat):
    return [c for c in sheet.stats[stat].contributions if c.modifier in PERCENTS]


def testBaseHealthIgnoresItems(gameData):
    assert baseHealth(gameData.hero("Haze"), 1) == 695
    assert baseHealth(gameData.hero("Haze"), 10) == 1010


def testColossusAddsAPercentOfBaseHealthOnly(gameData):
    sheet = calculateStats(gameData, "Haze", 10, ["Extra Health", "Colossus"])
    [bonus] = percentLines(sheet, "EMaxHealth")
    assert bonus.value == pytest.approx(252.5)  # 25% of 1010; Extra Health's 210 is not included
    assert bonus.source == "Colossus - BonusBaseHealth: 25% of 1010 base health"
    assert bonus.label == "estimated"
    assert sheet.get("EMaxHealth") == pytest.approx(1896.7)  # 1010 + 210 + 252.5 + 424.2 (7,200 souls: 42% of 1010)


def testGlassCannonTakesAPercentOfAllHealth(gameData):
    sheet = calculateStats(gameData, "Haze", 10, ["Glass Cannon", "Extra Health"])
    [loss] = percentLines(sheet, "EMaxHealth")
    assert loss.value == pytest.approx(-170.417)  # 13% of 1010 + 210 + 90.9 (800 souls: 9% of 1010) = 1310.9
    assert sheet.get("EMaxHealth") == pytest.approx(1140.483)


@pytest.mark.parametrize("items", [["Colossus", "Glass Cannon"], ["Glass Cannon", "Colossus"]])
def testMaxHealthPercentComesLastWhateverTheItemOrder(gameData, items):
    sheet = calculateStats(gameData, "Haze", 10, items)
    base, last = percentLines(sheet, "EMaxHealth")
    assert base.value == pytest.approx(252.5)
    assert last.value == pytest.approx(-219.271)  # 13% of 1010 + 252.5 + 424.2 (6,400 souls: 42%) = 1686.7
    assert sheet.get("EMaxHealth") == pytest.approx(1467.429)


def testPercentsLeaveNoLineOfTheirOwn(gameData):
    sheet = calculateStats(gameData, "Haze", 10, ["Colossus", "Glass Cannon", "Extra Stamina", "Boundless Spirit"])
    assert not set(PERCENTS) & set(sheet.stats)


def testStaminaRegenPercentsAddTogether(gameData):
    sheet = calculateStats(gameData, "Haze", 1, ["Extra Stamina", "Kinetic Dash"])
    # 0.222222 a second, +12% and +12% = x1.24
    assert sheet.get("EStaminaRegenPerSecond") == pytest.approx(0.27555528)


def testSwitchedOnPercentGoesTheSameWay(gameData):
    bonusId = "Celestial Blessing: StaminaCooldownReduction"
    off = calculateStats(gameData, "Haze", 1, ["Celestial Blessing"])
    on = calculateStats(gameData, "Haze", 1, ["Celestial Blessing"], [bonusId])
    assert off.get("EStaminaRegenPerSecond") == pytest.approx(0.222222)
    assert on.get("EStaminaRegenPerSecond") == pytest.approx(0.444444)  # +100%
    assert "(switched on)" in percentLines(on, "EStaminaRegenPerSecond")[0].source


def testSpiritPowerPercentCountsItems(gameData):
    sheet = calculateStats(gameData, "Haze", 10, ["Boundless Spirit"])
    # 9 level-ups x 0.5 + 30 from the item + 45 for 6,400 souls = 79.5, then +15%
    assert sheet.get("ETechPower") == pytest.approx(91.425)
