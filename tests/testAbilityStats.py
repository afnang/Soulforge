"""Tests for ability damage, against the real 2026-12-09 snapshot (build 6899).

Every listed number in the sums below was read from the snapshot by hand.
"""

import pytest

from soulforge.abilityStats import calculateAbilities
from soulforge.statCalculator import calculateStats
from soulforge.webApi import buildStatSheet


def abilityFor(gameData, hero, name, level=1, items=()):
    sheet = calculateStats(gameData, hero, level, list(items))
    return sheet, next(a for a in calculateAbilities(gameData, sheet) if a.name == name)


def lineFor(ability, name):
    return next(line for line in ability.lines if line.name == name)


def testEveryPlayableHeroHasFourAbilities(gameData):
    assert len(gameData.abilities) == 176
    for name in gameData.heroes:
        abilities = calculateAbilities(gameData, calculateStats(gameData, name))
        assert len(abilities) == 4
        assert all(ability.lines or ability.notes for ability in abilities), name


def testLightningBallWithoutSpiritPower(gameData):
    # 75 DPS, scaling 0.5, tier 3 adds 58.5. Level 1 Seven has no spirit power.
    sheet, ball = abilityFor(gameData, "Seven", "Lightning Ball")
    assert sheet.get("ETechPower") == 0
    line = lineFor(ball, "Damage Per Second")
    assert (line.base.value, line.base.label) == (75, "extracted")
    assert (line.upgraded.value, line.upgraded.label) == (133.5, "estimated")
    assert (ball.cooldown.value, ball.cooldown.label) == (26, "extracted")


def testSpiritPowerAddsScaledDamage(gameData):
    sheet, ball = abilityFor(gameData, "Seven", "Lightning Ball", level=10)
    power = sheet.get("ETechPower")
    assert power > 0
    line = lineFor(ball, "Damage Per Second")
    assert line.base.value == pytest.approx(75 + 0.5 * power)
    assert line.base.label == "estimated"
    assert line.base.formula == f"75 base + 0.5 x {power:g} spirit power"
    assert line.upgraded.value == pytest.approx(133.5 + 0.5 * power)


def testUpgradesCanRaiseTheScaling(gameData):
    # Haze's Fixation does no spirit damage until tier 1: +40 and +0.8 scaling.
    sheet, fixation = abilityFor(gameData, "Haze", "Fixation", level=10)
    line = lineFor(fixation, "Spirit Damage")
    assert line.base.value == 0
    assert line.upgraded.value == pytest.approx(40 + 0.8 * sheet.get("ETechPower"))
    assert fixation.cooldown is None  # listed as 0


def testPercentUpgradeMatchesTheGamesText(gameData):
    # The game's text says "Damage Per Meter +120%": 5.5 x 2.2. Scaling 0.04 + 0.04.
    sheet, strike = abilityFor(gameData, "Lash", "Ground Strike", level=10)
    line = lineFor(strike, "Damage Per Meter")
    assert line.upgraded.value == pytest.approx(5.5 * 2.2 + 0.08 * sheet.get("ETechPower"))


def testScalingCanBeMultiplied(gameData):
    # Apollo's Perfect Damage: 65 + 65, scaling 1.55 x 1.15.
    sheet, advance = abilityFor(gameData, "Apollo", "Flawless Advance", level=10)
    line = lineFor(advance, "Perfect Damage")
    assert line.upgraded.value == pytest.approx(130 + 1.55 * 1.15 * sheet.get("ETechPower"))


def testUpgradeNameIgnoresCapitals(gameData):
    # The data upgrades "MinDps" but the property is "MinDPS": 13 + 6.
    _, aura = abilityFor(gameData, "Victor", "Aura of Suffering")
    assert lineFor(aura, "Minimum DPS").upgraded.value == 19


@pytest.mark.parametrize(
    ("hero", "ability", "leftOut"),
    [
        ("Vindicta", "Crow Familiar", "Bleed Damage"),  # percent of health
        ("Mina", "Rake", "Damage"),  # scales with "EStatsCount"
        ("Paradox", "Kinetic Carbine", "Max Damage"),  # scales with weapon power
        ("Silver", "Boot Kick", "Damage"),  # scales with light melee
        ("Kelvin", "Ice Path", "Explode Damage"),  # needs an upgrade we can't identify
        ("Victor", "Jumpstart", "Current Health"),  # percent of health
    ],
)
def testUnclearDamageIsNamedNotShown(gameData, hero, ability, leftOut):
    _, result = abilityFor(gameData, hero, ability)
    assert leftOut not in [line.name for line in result.lines]
    assert leftOut in result.notes[0]


def testPageGetsTheAbilities(gameData):
    data = buildStatSheet(gameData, "Seven", 1, [])
    assert [a["name"] for a in data["abilities"]] == ["Lightning Ball", "Static Charge", "Power Surge", "Storm Cloud"]
    rows = data["abilities"][0]["rows"]
    assert [(r["name"], r["total"], r["unit"]) for r in rows] == [
        ("Damage Per Second", 75, ""),
        ("Damage Per Second, fully upgraded", 133.5, ""),
        ("Cooldown, no upgrades", 26, " s"),
    ]
    keys = [row["key"] for ability in data["abilities"] for row in ability["rows"]]
    assert len(keys) == len(set(keys)) and all(row["formula"] for row in rows)
