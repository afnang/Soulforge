"""Tests for soul-spending bonuses, against the real 2026-12-09 snapshot (build 6899).

Extracted amounts used here: weapon 800 -> 9, 1,600 -> 12, 4,800 -> 46;
vitality 800 -> 9, 3,200 -> 20; spirit 1,600 -> 11.
"""

import pytest

from soulforge.gunStats import calculateGun
from soulforge.statCalculator import SPENDING_LINKS, calculateStats

WEAPON_DAMAGE = "MODIFIER_VALUE_WEAPON_DAMAGE_INCREASE"


def spendingBonus(sheet, stat):
    """The soul-spending part of a stat, or None if there isn't one."""
    found = [c for c in sheet.stats[stat].contributions if "souls spent" in c.source] if stat in sheet.stats else []
    assert len(found) <= 1
    return found[0] if found else None


def testVitalityIsAPercentOfBaseHealthWithoutItems(gameData):
    # Haze level 10: base health 695 + 9 x 35 = 1010. Extra Health costs 800 -> 9% of 1010 = 90.9.
    sheet = calculateStats(gameData, "Haze", 10, ["Extra Health"])
    bonus = spendingBonus(sheet, "EMaxHealth")
    assert bonus.value == pytest.approx(90.9)
    assert bonus.source == "800 souls spent on vitality items: 9% of 1010 base health"
    assert bonus.label == "estimated"
    assert sheet.get("EMaxHealth") == pytest.approx(1010 + 210 + 90.9)


def testWeaponUsesTheHighestAmountNotTheSum(gameData):
    # Two 800-soul weapon items = 1,600 souls -> 12, not 9 + 12.
    sheet = calculateStats(gameData, "Haze", 1, ["Extended Magazine", "Rapid Rounds"])
    bonus = spendingBonus(sheet, WEAPON_DAMAGE)
    assert bonus.value == 12
    assert bonus.source == "1,600 souls spent on weapon items"
    # Extended Magazine gives +8% itself: 5.26 x (1 + 20%).
    assert calculateGun(gameData, sheet).get("bulletDamage") == pytest.approx(5.26 * 1.20)


def testSpiritIsFlatSpiritPower(gameData):
    # Improved Spirit costs 1,600 -> 11 spirit power.
    sheet = calculateStats(gameData, "Haze", 1, ["Improved Spirit"])
    assert spendingBonus(sheet, "ETechPower").value == 11
    assert spendingBonus(sheet, "EMaxHealth") is None  # other categories get nothing
    assert spendingBonus(sheet, WEAPON_DAMAGE) is None


def testSpendingBetweenStepsKeepsTheLowerAmount(gameData):
    # Bullet Resilience 3,200 + Extra Health 800 = 4,000 souls: past 3,200 (20%), short of 4,800.
    sheet = calculateStats(gameData, "Haze", 1, ["Bullet Resilience", "Extra Health"])
    assert spendingBonus(sheet, "EMaxHealth").value == pytest.approx(695 * 0.20)


def testDraftOnlyItemsAreNotSpending(gameData):
    sheet = calculateStats(gameData, "Haze", 1, ["Infinite Rounds", "Shrink Ray", "Omnicharge Signet"])
    assert all(spendingBonus(sheet, stat) is None for stat in SPENDING_LINKS.values())


def testEveryHeroHasTheCategoriesWeLink(gameData):
    for hero in gameData.heroes.values():
        assert set(hero.costBonuses) == set(SPENDING_LINKS), hero.name
