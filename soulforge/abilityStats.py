"""Damage of a hero's four signature abilities for a build.

Each damage number is shown twice: with no ability upgrades, and with all
three upgrade tiers. Each shows the sum it did, so it can be checked by hand.

Labels:
- "extracted": the number is straight from game data. Neither spirit power
  nor an upgrade changes it.
- "estimated": spirit power or an upgrade changed it, using OUR rules below,
  which are not yet checked in-game.

Our rules (assumptions until checked in-game):
- Damage = listed value + scaling x spirit power. The scaling is the data's
  stat_scale, when its scale function is tech_damage (for spirit power, or with
  no stat named) or single_stat for spirit power (ETechPower).
- Upgrades, by the data's upgrade_type:
    none or EAddToBase   adds to the listed value
    EAddToScale          adds to the scaling
    EMultiplyBase        is a percent: 120 means +120% (the game's own text
                         for Lash's Ground Strike says "+120%")
    EMultiplyScale       multiplies the scaling: 1.15 means x 1.15
- Upgrade names are matched ignoring capitals: the data upgrades "MinDps" on
  Victor's Aura of Suffering, but the property is called "MinDPS".
- What counts as a damage number: its label says "damage" or "DPS", its unit
  isn't a percent, and the data marks it as spirit damage (css_class
  tech_damage, or the tech_damage scale function).
- Left out, and named in the ability's notes: damage given as a percent, and
  damage that depends on something else (weapon damage, melee, level) or on a
  stat we can't identify (Mina's Rake says "EStatsCount").
- Also left out and named: damage that needs an upgrade we can't identify
  (required_upgrade_bits, only on Kelvin's Ice Path).
- A cooldown listed as 0 is not shown.
"""

from __future__ import annotations

import re
from collections import Counter

from pydantic import BaseModel, ConfigDict

from soulforge.gunStats import GunStat
from soulforge.models import Ability, AbilityProperty, GameData, PropertyUpgrade, readNumber
from soulforge.statCalculator import Contribution, StatSheet

SPIRIT_POWER = "ETechPower"
TECH_DAMAGE_SCALING = "scale_function_tech_damage"
SAYS_DAMAGE = re.compile(r"damage|dps", re.IGNORECASE)
MAYBE_DAMAGE = re.compile(r"damage|dps|current health", re.IGNORECASE)  # worth naming when left out
NOT_DEALT = re.compile(r"resist|reduction|threshold|^time", re.IGNORECASE)  # says "damage" but isn't damage dealt

ABILITY_NOT_MODELLED = [
    "ability damage per second over a fight, and the target's spirit resist: ability damage is shown before resist",
    "ability cooldowns are the listed ones: upgrades and cooldown reduction aren't counted",
    "item effects and ability upgrades that boost ability damage or give spirit power while an ability is used",
]


class AbilityLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    unit: str
    base: GunStat  # no upgrades
    upgraded: GunStat  # all three tiers


class AbilitySheet(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    lines: list[AbilityLine]
    cooldown: GunStat | None
    notes: list[str]

    def explain(self) -> str:
        out = [f"Ability: {self.name}"]
        rows = [
            row
            for line in self.lines
            for row in ((line.name, line.unit, line.base), (f"{line.name}, fully upgraded", line.unit, line.upgraded))
        ]
        if self.cooldown:
            rows.append(("Cooldown, no upgrades", " s", self.cooldown))
        for name, unit, stat in rows:
            out.append(f"{name} = {stat.value:g}{unit}  [{stat.label}]")
            out.append(f"    = {stat.formula}")
            out += [f"    {c.value:g}  {c.label}  {c.source}" for c in stat.inputs]
        return "\n".join(out + [f"Note: {note}" for note in self.notes])


def _spiritScaling(prop: AbilityProperty) -> float | None:
    """Damage gained per point of spirit power. None if it scales in a way we can't work out."""
    function = prop.scaleFunction
    if function is None:
        return 0.0
    stat = function.specificStatScaleType
    if (function.className == TECH_DAMAGE_SCALING and stat in (None, SPIRIT_POWER)) or (
        function.className == "scale_function_single_stat" and stat == SPIRIT_POWER
    ):
        return function.statScale or 0.0
    return None


def _upgradesFor(ability: Ability, propName: str) -> list[tuple[int, PropertyUpgrade]]:
    return [
        (tier, upgrade)
        for tier, group in enumerate(ability.upgrades, start=1)
        for upgrade in group.propertyUpgrades
        if upgrade.name.lower() == propName.lower()
    ]


def _canShow(prop: AbilityProperty, upgrades: list[tuple[int, PropertyUpgrade]]) -> bool:
    isSpirit = prop.cssClass == "tech_damage" or (
        prop.scaleFunction is not None and prop.scaleFunction.className == TECH_DAMAGE_SCALING
    )
    return (
        isSpirit
        and bool(SAYS_DAMAGE.search(prop.label or ""))
        and not prop.requiredUpgradeBits
        and "%" not in (prop.postfix or "")
        and prop.number is not None
        and _spiritScaling(prop) is not None
        and all(u.scaleStatFilter in (None, SPIRIT_POWER) and readNumber(u.bonus) is not None for _, u in upgrades)
    )


def _damage(
    ability: Ability, propName: str, sheet: StatSheet, upgrades: list[tuple[int, PropertyUpgrade]], key: str
) -> GunStat:
    prop = ability.properties[propName]
    listed, listedScale = prop.number or 0.0, _spiritScaling(prop) or 0.0
    bonuses: dict[str, list[float]] = {}
    for _, upgrade in upgrades:
        bonuses.setdefault(upgrade.upgradeType or "EAddToBase", []).append(readNumber(upgrade.bonus) or 0.0)

    added = sum(bonuses.get("EAddToBase", []))
    base, baseText = listed + added, f"{listed:g} base"
    if added:
        baseText += f" + {added:g} from upgrades"
    for percent in bonuses.get("EMultiplyBase", []):
        base *= 1 + percent / 100
        baseText = f"({baseText}) x (1 + {percent:g}% from upgrades)"

    addedScale = sum(bonuses.get("EAddToScale", []))
    scale, scaleText = listedScale + addedScale, f"{listedScale:g}"
    if addedScale:
        scaleText = f"({scaleText} + {addedScale:g} from upgrades)"
    for factor in bonuses.get("EMultiplyScale", []):
        scale *= factor
        scaleText += f" x {factor:g} from upgrades"

    inputs = [Contribution(value=listed, source=f"{ability.name} {propName}")]
    if listedScale:
        inputs.append(Contribution(value=listedScale, source=f"{ability.name} {propName} spirit scaling"))
    for tier, upgrade in upgrades:
        kind = f" ({upgrade.upgradeType})" if upgrade.upgradeType else ""
        inputs.append(
            Contribution(value=readNumber(upgrade.bonus) or 0.0, source=f"tier {tier} upgrade: {upgrade.name}{kind}")
        )
    spiritPower = sheet.get(SPIRIT_POWER)
    formula = baseText
    if scale:
        formula += f" + {scaleText} x {spiritPower:g} spirit power"
        line = sheet.stats.get(SPIRIT_POWER)
        inputs.append(
            Contribution(value=spiritPower, source="spirit power", label=line.label if line else "extracted")
        )
    changed = bool(upgrades) or bool(scale * spiritPower)
    return GunStat(
        key=key,
        value=base + scale * spiritPower,
        label="estimated" if changed else "extracted",
        formula=formula,
        inputs=inputs,
    )


def _calculateAbility(ability: Ability, sheet: StatSheet) -> AbilitySheet:
    shown: list[str] = []
    leftOut: list[str] = []
    for propName, prop in ability.properties.items():
        label = prop.label or ""
        if not MAYBE_DAMAGE.search(label) or NOT_DEALT.search(label):
            continue
        upgrades = _upgradesFor(ability, propName)
        if not (prop.number or upgrades) and _spiritScaling(prop) == 0:
            continue  # 0 now and 0 when upgraded: an unused number
        if _canShow(prop, upgrades):
            shown.append(propName)
        elif (prop.cssClass or "damage").endswith("damage") and not prop.providedPropertyType:
            leftOut.append(label)

    labels = Counter(ability.properties[propName].label for propName in shown)
    lines = []
    for propName in shown:
        prop = ability.properties[propName]
        name = prop.label or propName
        if labels[prop.label] > 1:  # two numbers share a label, so use the data's own names
            name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", propName)
        key = f"{ability.className}.{propName}"
        lines.append(
            AbilityLine(
                name=name,
                unit=(prop.postfix or "").rstrip(),
                base=_damage(ability, propName, sheet, [], key),
                upgraded=_damage(ability, propName, sheet, _upgradesFor(ability, propName), f"{key}.upgraded"),
            )
        )

    cooldownProp = ability.properties.get("AbilityCooldown")
    seconds = cooldownProp.number if cooldownProp else None
    cooldown = None
    if seconds:
        cooldown = GunStat(
            key=f"{ability.className}.cooldown",
            value=seconds,
            label="extracted",
            formula=f"{seconds:g} s (from the ability)",
            inputs=[Contribution(value=seconds, source=f"{ability.name} AbilityCooldown")],
        )

    notes = []
    if leftOut:
        names = ", ".join(dict.fromkeys(leftOut))
        notes.append(
            f"Not shown: {names}. It's a percent, depends on something other than spirit power, or the data isn't clear."
        )
    elif not lines:
        notes.append("Soulforge found no plain damage number for this ability.")
    return AbilitySheet(name=ability.name, lines=lines, cooldown=cooldown, notes=notes)


def calculateAbilities(gameData: GameData, sheet: StatSheet) -> list[AbilitySheet]:
    return [_calculateAbility(a, sheet) for a in gameData.heroAbilities(gameData.hero(sheet.hero))]
