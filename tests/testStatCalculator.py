"""Tests for the stat calculator, against the real 2026-12-09 snapshot (build 6899).

Expected values are worked out by hand from extracted numbers:
Haze max_health 695, +35 health per level-up, Extra Health +210.
Extra Health costs 800 souls, which adds 9% of base health: 9% of 1010 = 90.9 at level 10.
"""

import pytest

from soulforge.statCalculator import STAT_LINKS, calculateStats


def testLevelOneNoItemsIsJustStartingStats(gameData):
    sheet = calculateStats(gameData, "Haze", level=1)
    line = sheet.stats["EMaxHealth"]
    assert line.total == 695
    assert line.label == "extracted"
    assert sheet.skipped == []


def testLevelUpsAddHealth(gameData):
    # Level 10 = 9 standard level-ups in the data, 35 health each.
    assert calculateStats(gameData, "Haze", level=10).get("EMaxHealth") == 695 + 35 * 9


def testItemAddsHealthWithTrace(gameData):
    sheet = calculateStats(gameData, "Haze", level=10, itemNames=["Extra Health"])
    line = sheet.stats["EMaxHealth"]
    assert line.total == pytest.approx(695 + 315 + 210 + 90.9)
    assert line.label == "estimated"  # needed our STAT_LINKS rule and a sum
    assert [c.value for c in line.contributions] == pytest.approx([695, 315, 210, 90.9])
    assert "Extra Health" in line.contributions[2].source
    assert [c.label for c in line.contributions] == ["extracted"] * 3 + ["estimated"]


def testConditionalBonusesAreSkippedNotApplied(gameData):
    sheet = calculateStats(gameData, "Haze", itemNames=["Monster Rounds"])
    skippedNames = {s.property for s in sheet.skipped}
    assert "NonPlayerBonusWeaponPower" in skippedNames
    assert "MODIFIER_VALUE_WEAPON_DAMAGE_TO_NPC_INCREASE" not in sheet.stats


def testUnlinkedModifierKeepsItsOwnName(gameData):
    sheet = calculateStats(gameData, "Haze", itemNames=["Extended Magazine"])
    line = sheet.stats["MODIFIER_VALUE_AMMO_CLIP_SIZE_PERCENT"]
    assert line.total == 30
    assert line.label == "extracted"


def testSameInputsGiveSameOutput(gameData):
    build = dict(heroName="Haze", level=20, itemNames=["Extra Health", "Extended Magazine"])
    assert calculateStats(gameData, **build) == calculateStats(gameData, **build)


def testEveryLinkedStatExistsOnHeroes(gameData):
    # Guards STAT_LINKS against typos: each target must be a real starting stat
    # name, or ETechPower, which heroes have but don't list as a starting stat.
    names = {s.displayStatName for h in gameData.heroes.values() for s in h.startingStats.values()}
    assert set(STAT_LINKS.values()) <= names | {"ETechPower"}


def testExplainMentionsEverySource(gameData):
    text = calculateStats(gameData, "Haze", level=10, itemNames=["Extra Health"]).explain(["EMaxHealth"])
    assert "EMaxHealth = 1310.9  [estimated]" in text
    assert "starting_stats.max_health" in text
    assert "Extra Health - BonusHealth" in text


def testUnknownItemRaises(gameData):
    with pytest.raises(KeyError):
        calculateStats(gameData, "Haze", itemNames=["Not An Item"])


def testItemListedTwiceIsRejected(gameData):
    # Counting it twice would give Haze 695 + 210 + 210 health.
    with pytest.raises(ValueError, match="Extra Health is listed more than once"):
        calculateStats(gameData, "Haze", itemNames=["Extra Health", "Extra Health"])


def testSwitchingOnASometimesBonusCountsIt(gameData):
    # Improved Spirit's +75 health is "unclassified", so it is left out unless switched on.
    off = calculateStats(gameData, "Haze", 1, ["Improved Spirit"])
    on = calculateStats(gameData, "Haze", 1, ["Improved Spirit"], ["Improved Spirit: BonusHealth"])
    assert on.get("EMaxHealth") == off.get("EMaxHealth") + 75
    bonus = next(s for s in on.skipped if s.id == "Improved Spirit: BonusHealth")
    assert bonus.switchedOn  # still listed, so the page can untick it


def testBadSwitchesAreRefused(gameData):
    with pytest.raises(ValueError, match="isn't a 'sometimes' bonus"):
        calculateStats(gameData, "Haze", 1, [], ["Improved Spirit: BonusHealth"])  # item not in build
    with pytest.raises(ValueError, match="changes the enemy"):
        calculateStats(gameData, "Haze", 1, ["Suppressor"], ["Suppressor: FireRateSlow"])
