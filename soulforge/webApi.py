"""Turns game data and stat sheets into simple JSON for the web page.

These are plain functions (no web server in here), so they are easy to test.
The page never calculates anything itself: it asks for a stat sheet and
shows what comes back. All rules stay in Python.
"""

from __future__ import annotations

import re
from typing import Any

from soulforge.abilityStats import ABILITY_NOT_MODELLED, AbilitySheet, calculateAbilities
from soulforge.buildFinder import LIMITS, findBestBuild
from soulforge.gunStats import (
    BULLET_DAMAGE_FROM_LEVEL,
    BULLET_DAMAGE_FROM_SPIRIT,
    MAGAZINE_FROM_SPIRIT,
    SPECIAL_GUN_NOTES,
    GunSheet,
    GunStat,
    calculateGun,
    reachMetres,
    timeToKill,
)
from soulforge.models import GameData, Hero, ShopItem
from soulforge.statCalculator import StatLine, StatSheet, calculateStats

# How stats are grouped and named on the page. Presentation only: it changes
# no numbers. A "%" unit is shown where the game's own item text uses "%".
STAT_GROUPS: list[tuple[str, str, list[tuple[str, str, str]]]] = [
    ("Vitality", "vitality", [
        ("EMaxHealth", "Max health", ""),
        ("EBaseHealthRegen", "Health regen", "/s"),
        ("EOOCHealthRegen", "Out-of-combat regen", "/s"),
        ("MODIFIER_VALUE_BULLET_ARMOR_DAMAGE_RESIST", "Bullet resist", "%"),
        ("MODIFIER_VALUE_TECH_RESIST", "Spirit resist", "%"),
        ("MODIFIER_VALUE_MELEE_RESIST", "Melee resist", "%"),
        ("MODIFIER_VALUE_STATUS_RESISTANCE", "Debuff resist", "%"),
    ]),
    ("Weapon", "weapon", [
        ("MODIFIER_VALUE_WEAPON_DAMAGE_INCREASE", "Weapon damage", "%"),
        ("MODIFIER_VALUE_FIRE_RATE", "Fire rate", "%"),
        ("MODIFIER_VALUE_AMMO_CLIP_SIZE_PERCENT", "Ammo", "%"),
        ("MODIFIER_VALUE_BONUS_BULLET_SPEED_PERCENT", "Bullet speed", "%"),
        ("MODIFIER_VALUE_BULLET_LIFESTEAL", "Bullet lifesteal", "%"),
        ("ELightMeleeDamage", "Light melee", ""),
        ("EHeavyMeleeDamage", "Heavy melee", ""),
        ("MODIFIER_VALUE_MELEE_DAMAGE_INCREASE", "Melee damage", "%"),
    ]),
    ("Spirit", "spirit", [
        ("ETechPower", "Spirit power", ""),
        ("MODIFIER_VALUE_COOLDOWN_REDUCTION_PERCENTAGE", "Cooldown reduction", "%"),
        ("MODIFIER_VALUE_TECH_RANGE_PERCENT", "Ability range", "%"),
        ("MODIFIER_VALUE_BONUS_ABILITY_DURATION_PERCENTAGE", "Ability duration", "%"),
        ("MODIFIER_VALUE_TECH_LIFESTEAL", "Spirit lifesteal", "%"),
    ]),
    ("Movement", "neutral", [
        ("EMaxMoveSpeed", "Move speed", " m/s"),
        ("ESprintSpeed", "Sprint speed", " m/s"),
        ("EStamina", "Stamina", ""),
    ]),
]

# Already counted in the gun's bullet damage and magazine, so not shown again on their own.
IN_GUN = {BULLET_DAMAGE_FROM_LEVEL, BULLET_DAMAGE_FROM_SPIRIT, MAGAZINE_FROM_SPIRIT}

HEADLINE_STATS = ["EMaxHealth", "ETechPower", "EMaxMoveSpeed"]

# Gun stats, in the order the page shows them.
GUN_NAMES: dict[str, tuple[str, str]] = {
    "damagePerSecond": ("Damage per second", ""),
    "damagePerSecondFullSpeed": ("Damage per second at full speed", ""),
    "bulletDamage": ("Bullet damage", ""),
    "bulletsPerShot": ("Bullets per shot", ""),
    "shotsPerSecond": ("Shots per second", ""),
    "shotsPerSecondFullSpeed": ("Shots per second at full speed", ""),
    "magazine": ("Magazine", ""),
    "damagePerMagazine": ("Damage per magazine", ""),
    "reloadTime": ("Reload time", " s"),
    "timeToKill": ("Time to kill", " s"),
}

STAT_NAMES = {key: (name, unit) for _, _, rows in STAT_GROUPS for key, name, unit in rows}


def friendlyStatName(key: str) -> str:
    """Readable fallback name: "MODIFIER_VALUE_HEAL_AMP_CAST_PERCENT" -> "Heal amp cast percent"."""
    if key in STAT_NAMES:
        return STAT_NAMES[key][0]
    text = key.removeprefix("MODIFIER_VALUE_")
    if text.startswith("E") and text[1:2].isupper() and "_" not in text:
        text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text[1:])  # EMoveAcceleration -> Move Acceleration
    text = text.replace("_", " ").lower()
    return text[:1].upper() + text[1:]


def _image(images: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        if images.get(key):
            return images[key]
    return None


def heroSummary(hero: Hero) -> dict[str, Any]:
    color = hero.colors.get("style_hex") or "#c6a269"
    return {
        "name": hero.name,
        "color": color,
        "image": _image(hero.images, "icon_image_small_webp", "icon_image_small"),
        "card": _image(hero.images, "icon_hero_card_webp", "icon_hero_card"),
        "role": (hero.heroType or "").capitalize(),
        "tags": [tag for tag in hero.tags if isinstance(tag, str)],
        "maxLevel": hero.maxLevel,
    }


def itemSummary(item: ShopItem, gameData: GameData) -> dict[str, Any]:
    bonuses = []
    for propName, prop in item.statBonuses().items():
        bonuses.append({
            "label": prop.label or friendlyStatName(prop.providedPropertyType or propName),
            "value": prop.number,
            "postfix": prop.postfix or "",
            "kind": prop.bonusKind,
            "note": prop.conditional,
        })
    return {
        "name": item.name,
        "slot": item.itemSlotType,
        "tier": item.itemTier,
        "cost": item.cost,
        "image": item.shopImageWebp or item.shopImage or item.imageWebp or item.image,
        "isActive": item.isActiveItem,
        "bonuses": bonuses,
        "componentNames": [i.name for i in gameData.shopItems.values() if i.className in (item.componentItems or [])],
    }


def buildCatalog(gameData: GameData) -> dict[str, Any]:
    heroes = sorted(gameData.heroes.values(), key=lambda h: h.name)
    items = sorted(gameData.shopItems.values(), key=lambda i: (i.itemSlotType, i.itemTier, i.cost, i.name))
    return {
        "patchId": gameData.patchId,
        "clientVersion": gameData.clientVersion,
        "heroes": [heroSummary(h) for h in heroes],
        "items": [itemSummary(i, gameData) for i in items],
    }


def _statRow(line: StatLine) -> dict[str, Any]:
    name = friendlyStatName(line.stat)
    unit = STAT_NAMES.get(line.stat, ("", ""))[1]
    return {
        "key": line.stat,
        "name": name,
        "unit": unit,
        "total": round(line.total, 4),
        "label": line.label,
        "contributions": [
            {"value": round(c.value, 4), "source": c.source, "modifier": c.modifier, "label": c.label}
            for c in line.contributions
        ],
    }


def _emptyRow(key: str) -> dict[str, Any]:
    """A stat nothing contributes to yet. It has no label: there is no number to label."""
    return {
        "key": key,
        "name": friendlyStatName(key),
        "unit": STAT_NAMES.get(key, ("", ""))[1],
        "total": 0,
        "label": None,
        "contributions": [],
    }


def _gunRow(stat: GunStat, name: str | None = None) -> dict[str, Any]:
    defaultName, unit = GUN_NAMES.get(stat.key, (stat.key, ""))
    return {
        "key": stat.key,
        "name": name or defaultName,
        "unit": unit,
        "total": round(stat.value, 4),
        "label": stat.label,
        "formula": stat.formula,
        "contributions": [
            {"value": round(c.value, 4), "source": c.source, "modifier": c.modifier, "label": c.label}
            for c in stat.inputs
        ],
    }


def _gunSection(gun: GunSheet) -> dict[str, Any]:
    rows = [
        _gunRow(gun.stats[key])
        for key in GUN_NAMES
        if key in gun.stats and not (key == "bulletsPerShot" and gun.get(key) == 1)
    ]
    return {"name": gun.gunName, "rows": rows, "notes": gun.notes}


def _abilitySection(ability: AbilitySheet) -> dict[str, Any]:
    rows = []
    for line in ability.lines:
        rows.append({**_gunRow(line.base, line.name), "unit": line.unit})
        if line.upgraded.value != line.base.value:
            rows.append({**_gunRow(line.upgraded, f"{line.name}, fully upgraded"), "unit": line.unit})
    if ability.cooldown:
        rows.append({**_gunRow(ability.cooldown, "Cooldown, no upgrades"), "unit": " s"})
    return {"name": ability.name, "rows": rows, "notes": ability.notes}


def _duel(
    gameData: GameData, sheet: StatSheet, gun: GunSheet, opponent: tuple, distance: int, headshots: int
) -> dict[str, Any]:
    theirSheet = calculateStats(gameData, *opponent)
    theirGun = calculateGun(gameData, theirSheet)
    them = theirSheet.hero
    guns = (("Your", gun), (f"{them}'s", theirGun))
    reachNotes = [
        f"{who} bullets are listed as reaching about {reachMetres(g.weapon):.0f} m, so they may not hit at {distance} m."
        for who, g in guns
        if distance > reachMetres(g.weapon)
    ]
    spinNotes = [f"{who} gun: {SPECIAL_GUN_NOTES['spinsUp']}" for who, g in guns if g.weapon.spinsUp]
    return {
        "opponent": {"hero": them, "level": theirSheet.level, "items": theirSheet.items},
        "rows": [
            {**_gunRow(timeToKill(gun, theirSheet, distance, headshots), name=f"You kill {them}"), "key": "youKill"},
            {**_gunRow(timeToKill(theirGun, sheet, distance, headshots), name=f"{them} kills you"), "key": "theyKill"},
        ],
        "notes": reachNotes + spinNotes,
        "mayNotReach": bool(reachNotes),
    }


def buildStatSheet(
    gameData: GameData,
    heroName: str,
    level: int,
    itemNames: list[str],
    opponent: tuple | None = None,  # (hero, level, items[, switched-on bonus ids])
    switchedOn: list[str] | None = None,
    distance: int = 0,  # metres, for the duel
    headshots: int = 0,  # % of shots, for the duel
) -> dict[str, Any]:
    sheet: StatSheet = calculateStats(gameData, heroName, level, itemNames, switchedOn)
    gun = calculateGun(gameData, sheet)
    hero = gameData.hero(heroName)
    shown: set[str] = set()
    groups = []
    for title, theme, rows in STAT_GROUPS:
        groupRows = [_statRow(sheet.stats[key]) for key, _, _ in rows if key in sheet.stats]
        shown.update(row["key"] for row in groupRows)
        if groupRows:
            groups.append({"title": title, "theme": theme, "rows": groupRows})
    others = [
        _statRow(line)
        for key, line in sorted(sheet.stats.items(), key=lambda kv: friendlyStatName(kv[0]))
        if key not in shown and key not in IN_GUN and line.total != 0
    ]
    headline = [_statRow(sheet.stats[key]) if key in sheet.stats else _emptyRow(key) for key in HEADLINE_STATS]
    headline.insert(2, _gunRow(gun.stats["damagePerSecond"], name="Gun DPS"))
    return {
        "hero": sheet.hero,
        "level": sheet.level,
        "soulsForLevel": hero.levelInfo[str(level)].requiredGold,
        "items": sheet.items,
        "totalCost": sum(gameData.shopItem(name).cost for name in sheet.items),
        "headline": headline,
        "gun": _gunSection(gun),
        "duel": _duel(gameData, sheet, gun, opponent, distance, headshots) if opponent else None,
        "abilities": [_abilitySection(a) for a in calculateAbilities(gameData, sheet)],
        "groups": groups,
        "others": others,
        "skipped": [s.model_dump() for s in sheet.skipped],
        "notModelled": sheet.notModelled + gun.notModelled + ABILITY_NOT_MODELLED,
    }


def buildBestBuild(gameData: GameData, heroName: str, level: int, budget: int) -> dict[str, Any]:
    best = findBestBuild(gameData, heroName, level, budget)
    return {
        "hero": heroName,
        "level": level,
        "budget": budget,
        "items": best.items,
        "totalCost": best.totalCost,
        "damagePerSecond": round(best.damagePerSecond.value, 4),
        "label": best.damagePerSecond.label,
        "limits": LIMITS,
    }
