"""Tests for the strict models, run against the REAL saved snapshot.

The expected numbers here (e.g. Haze's 695 health) are extracted from the
2026-12-09 snapshot (game build 6899). If you re-fetch that patch and they
change, the data changed, not the code.
"""

import copy

import pytest
from pydantic import ValidationError

from soulforge.models import GameDataChanged, Hero, ItemProperty, ShopItem, parseGameData


def testEveryHeroValidates(snapshot):
    for raw in snapshot.heroes:
        Hero.model_validate(raw)
    assert len(snapshot.heroes) == 65


def testEveryShopItemValidates(snapshot):
    raws = [raw for raw in snapshot.items if raw["type"] == "upgrade"]
    for raw in raws:
        ShopItem.model_validate(raw)
    assert len(raws) == 250


def testOnlyPlayableHeroesAndBuyableItemsAreKept(gameData):
    assert len(gameData.heroes) == 44
    assert len(gameData.shopItems) == 173
    assert all(h.isPlayable for h in gameData.heroes.values())
    assert all(i.isBuyable for i in gameData.shopItems.values())


def testHazeStartingStatsAndLevels(gameData):
    haze = gameData.hero("Haze")
    assert haze.startingStats["max_health"].value == 695
    assert haze.startingStats["max_health"].displayStatName == "EMaxHealth"
    assert haze.standardLevelUpUpgrades["MODIFIER_VALUE_BASE_HEALTH_FROM_LEVEL"] == 35.0
    assert haze.maxLevel == 36
    assert haze.levelUpsReached(1) == 0
    assert haze.levelUpsReached(2) == 1
    assert haze.levelUpsReached(36) == 35


def testLevelOutOfRangeIsRejected(gameData):
    with pytest.raises(ValueError):
        gameData.hero("Haze").levelUpsReached(37)


def testExtraHealthIsAnAlwaysOnHealthBonus(gameData):
    item = gameData.shopItem("Extra Health")
    assert (item.cost, item.itemTier, item.itemSlotType) == (800, 1, "vitality")
    bonus = item.statBonuses()["BonusHealth"]
    assert bonus.number == 210
    assert bonus.providedPropertyType == "MODIFIER_VALUE_HEALTH_MAX"
    assert bonus.bonusKind == "always"


def testMonsterRoundsNpcBonusIsConditional(gameData):
    bonus = gameData.shopItem("Monster Rounds").properties["NonPlayerBonusWeaponPower"]
    assert bonus.conditional == "against NPCs"
    assert bonus.bonusKind == "conditional"


def testEveryStatBonusHasANumber(gameData):
    for item in gameData.shopItems.values():
        for prop in item.statBonuses().values():
            assert prop.number is not None


def testUnknownNameGivesClearError(gameData):
    with pytest.raises(KeyError, match="Not A Hero"):
        gameData.hero("Not A Hero")


# ---- tests below use small FAKE data to check the code's behaviour


def testUnknownFieldIsRejected():
    with pytest.raises(ValidationError):
        ItemProperty.model_validate({"value": "1", "brand_new_field": True})


@pytest.mark.parametrize(
    ("value", "expected"),
    [("210", 210.0), ("1.75m", 1.75), ("-40", -40.0), (23.0, 23.0), (None, None), ("abc", None)],
)
def testNumberParsing(value, expected):
    assert ItemProperty(value=value).number == expected


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"tooltip_section": "innate"}, "always"),
        ({"tooltip_section": "innate", "usage_flags": ["ConditionallyApplied"]}, "conditional"),
        ({"tooltip_section": "innate", "conditional": "against NPCs"}, "conditional"),
        ({"tooltip_section": "passive"}, "conditional"),
        ({"tooltip_section": "active"}, "conditional"),
        ({}, "unclassified"),
    ],
)
def testBonusKind(fields, expected):
    prop = ItemProperty.model_validate({"value": "5", "provided_property_type": "X", **fields})
    assert prop.bonusKind == expected


def testNewApiFieldGivesAPlainMessage(snapshot):
    heroes = copy.deepcopy(snapshot.heroes)
    heroes[0]["brand_new_field"] = 1
    changed = snapshot.model_copy(update={"heroes": heroes})
    with pytest.raises(GameDataChanged, match="has changed shape") as error:
        parseGameData(changed)
    assert "brand_new_field" in str(error.value)
