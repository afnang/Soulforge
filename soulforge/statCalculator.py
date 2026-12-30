"""Stat calculator: hero + level + items -> final stats, with a trace.

Every final stat is a `StatLine`: a total plus the list of contributions that
made it, each saying where its number came from. Nothing is hidden.

Where the numbers come from (all "extracted" from game data):
- the hero's starting_stats              (e.g. EMaxHealth 695)
- standard level-up upgrades x level-ups (e.g. +35 health per level-up)
- always-on item bonuses                 (e.g. Extra Health: +210)
- soul-spending bonus amounts            (cost_bonuses, e.g. 800 souls: 9)
- the hero's scaling_stats               (e.g. Haze's EClipSize: 0.5 per spirit power)

The RULES we add (these make a total "estimated" until checked in-game):
- STAT_LINKS below: which MODIFIER_VALUE_* adds into which hero stat. The
  game data does not spell this link out; we matched them by name.
- Contributions to one stat are added together (simple sum).
- Four percent bonuses are turned into an amount of the stat they change (step 5
  of calculateStats). Matched by name, and always "estimated":
  - base health = starting health + level-up health, without items. A
    base-health percent (Colossus) is taken from that.
  - a max-health percent (Glass Cannon) comes last: it is taken from all the
    health added up so far, including the base-health bonus.
  - a spirit power or stamina regen percent is taken from all of that stat
    added up so far, items included.
  - two percents of the same kind add together; they don't multiply each other.
- Only "always" item bonuses are applied. Conditional and unclassified ones
  are listed in `skipped` so you can see what was left out. You can switch
  one on (by its id, "Item: Property") to count it, e.g. while an active
  item is running.
- Bonuses that slow the ENEMY's fire rate never change your own stats. When
  switched on they go in `enemySlows`, and the duel uses them (see gunStats).
- Soul-spending bonuses: the data gives the amounts but not the stat. Weapon
  items raise weapon damage %, vitality items raise health by a % of base
  health, and spirit items raise spirit power (a flat amount).
  Source: https://deadlock.wiki/Items (its table matches our data exactly).
- The amounts are running totals, so only the highest one reached counts.
  Source: the "Accumulative" column of the same table.
- Base health = starting health + level-ups. Health from items is not part of it.
  Source: https://deadlock.wiki/Health
- Souls spent = the full cost of each listed item. Tier 5 items don't count:
  players get them from the Street Brawl draft instead of buying them.
  Source: https://games.gg/deadlock/guides/deadlock-street-brawl-legendary-items/
- Weapon damage % from spending is added to weapon damage % from items (our
  simple sum again; we found no source for how the two combine).
- Hero stats that grow with spirit power (scaling_stats): amount added =
  scale x the hero's final spirit power, added flat to that stat.
- HERO_STAT_LINKS below: which line a hero's own resist or fire rate goes on,
  so it adds up with the item bonuses for the same thing.
- Warden's data lists his fire rate growth twice: +0.008 shots per second and
  +0.21% fire rate. On his base 3.81 shots per second those are the same
  amount (0.008 / 3.81 = 0.21%), so only the % one is counted.

Not modelled yet (listed in every result's `notModelled`): other percent bonuses
that change another stat, and how resistances stack.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from soulforge.models import BonusKind, GameData, Hero, ShopItem

Label = Literal["extracted", "estimated"]

# OUR rule: which modifier adds into which hero stat (matched by name, not given by the data).
# A modifier missing from here still shows up, under its own MODIFIER_VALUE_* name.
STAT_LINKS: dict[str, str] = {
    "MODIFIER_VALUE_BASE_HEALTH_FROM_LEVEL": "EMaxHealth",
    "MODIFIER_VALUE_HEALTH_MAX": "EMaxHealth",
    "MODIFIER_VALUE_TECH_POWER": "ETechPower",
    "MODIFIER_VALUE_MOVEMENT_SPEED_MAX": "EMaxMoveSpeed",
    "MODIFIER_VALUE_SPRINT_SPEED_BONUS": "ESprintSpeed",
    "MODIFIER_VALUE_OUT_OF_COMBAT_HEALTH_REGEN": "EOOCHealthRegen",
    "MODIFIER_VALUE_STAMINA": "EStamina",
}

# OUR rule: which stat each shop category's soul-spending bonus raises (sources in the notes at the top).
SPENDING_LINKS: dict[str, str] = {
    "weapon": "MODIFIER_VALUE_WEAPON_DAMAGE_INCREASE",
    "vitality": "EMaxHealth",  # the bonus is a % of base health
    "spirit": "ETechPower",
}
DRAFT_ONLY_TIER = 5  # Street Brawl items: drafted, not bought

# OUR rule, the other way round: hero stats that share a line with item bonuses.
HERO_STAT_LINKS: dict[str, str] = {
    "EBulletArmorDamageReduction": "MODIFIER_VALUE_BULLET_ARMOR_DAMAGE_RESIST",
    "ETechArmorDamageReduction": "MODIFIER_VALUE_TECH_RESIST",
    "EFireRate": "MODIFIER_VALUE_FIRE_RATE",
}

NOT_MODELLED = [
    "soul-spending bonuses from tier 5 items: they are drafted in Street Brawl, not bought, so they count as 0 souls",
    "percent bonuses that change another stat: only health, spirit power, stamina regen and gun ones are applied, the rest are shown on their own line",
    "how resistances stack: their lines are plain sums",
    "item upgrade paths: a link or command that lists both an upgrade and an item it is built from counts both",
]


class Contribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: float
    source: str  # human-readable: where this number came from
    modifier: str | None = None  # the data's own name for it, if it differs from the line's
    label: Label = "extracted"


class StatLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    stat: str
    contributions: list[Contribution]

    @property
    def total(self) -> float:
        return sum(c.value for c in self.contributions)

    @property
    def label(self) -> Label:
        """One extracted number stored under its own name is "extracted".
        Anything that needed our rules (a link or a sum) is "estimated"."""
        if len(self.contributions) == 1 and self.contributions[0].label == "extracted":
            only = self.contributions[0]
            if only.modifier is None or only.modifier == self.stat:
                return "extracted"
        return "estimated"


class SkippedBonus(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str  # "Item: Property", used to switch it on
    switchedOn: bool = False  # True: you chose to count it, so it IS in the stats
    affectsEnemy: bool = False  # changes the other hero, so it only counts in the duel
    item: str
    property: str
    modifier: str
    value: float
    kind: BonusKind
    reason: str


class StatSheet(BaseModel):
    model_config = ConfigDict(frozen=True)

    hero: str
    level: int
    items: list[str]
    patchId: str
    clientVersion: int | None
    stats: dict[str, StatLine]
    skipped: list[SkippedBonus]
    enemySlows: list[Contribution]  # switched-on fire rate slows (%) on the other hero
    notModelled: list[str]

    def get(self, stat: str) -> float:
        return self.stats[stat].total if stat in self.stats else 0.0

    def explain(self, stats: list[str] | None = None) -> str:
        """A readable trace. Pass `stats` to show only some lines."""
        names = stats if stats is not None else sorted(self.stats)
        items = ", ".join(self.items) or "none"
        out = [
            f"{self.hero}, level {self.level}, items: {items}",
            f"(patch {self.patchId}, game build {self.clientVersion})",
            "",
        ]
        for name in names:
            line = self.stats.get(name)
            if line is None:
                out.append(f"{name} = 0 (no sources)")
                continue
            out.append(f"{name} = {line.total:g}  [{line.label}]")
            for c in line.contributions:
                via = f" ({c.modifier})" if c.modifier and c.modifier != name else ""
                out.append(f"    {c.value:+g}  {c.label}  {c.source}{via}")
        if self.skipped:
            out += ["", "Bonuses that only work some of the time:"]
            for s in self.skipped:
                state = "  [switched on]" if s.switchedOn else ""
                out.append(f"    {s.item} - {s.property} {s.value:+g} ({s.modifier}): {s.reason}{state}")
        out += ["", "Not modelled yet:"] + [f"    - {n}" for n in self.notModelled]
        return "\n".join(out)


SKIP_REASONS: dict[BonusKind, str] = {
    "conditional": "only applies in some situations",
    "unclassified": "data doesn't say whether it is always on",
}
ENEMY_FLAG = "ConditionallyEnemyApplied"
FIRE_RATE_SLOW = "MODIFIER_VALUE_FIRE_RATE_SLOW"


def baseHealth(hero: Hero, level: int) -> float:
    """Starting health + level-up health, without items (our rule)."""
    starting = sum(s.value for s in hero.startingStats.values() if s.displayStatName == "EMaxHealth")
    perLevel = hero.standardLevelUpUpgrades.get("MODIFIER_VALUE_BASE_HEALTH_FROM_LEVEL", 0.0)
    return starting + perLevel * hero.levelUpsReached(level)


def spendingBonus(hero: Hero, category: str, spent: int) -> float:
    """The highest soul-spending bonus reached in one shop category."""
    return max((b.bonus for b in hero.costBonuses[category] if b.goldThreshold <= spent), default=0.0)


def calculateStats(
    gameData: GameData,
    heroName: str,
    level: int = 1,
    itemNames: list[str] | None = None,
    switchedOn: list[str] | None = None,  # ids of "sometimes" bonuses to count anyway
) -> StatSheet:
    hero: Hero = gameData.hero(heroName)
    itemNames = itemNames or []
    for name in itemNames:
        if itemNames.count(name) > 1:
            raise ValueError(f"{name} is listed more than once")
    items: list[ShopItem] = [gameData.shopItem(name) for name in itemNames]
    lines: dict[str, list[Contribution]] = {}

    def add(stat: str, contribution: Contribution) -> None:
        lines.setdefault(stat, []).append(contribution)

    # 1. Starting stats (extracted).
    for key, stat in hero.startingStats.items():
        name = stat.displayStatName
        add(
            HERO_STAT_LINKS.get(name, name),
            Contribution(
                value=stat.value,
                source=f"{hero.name} starting_stats.{key}",
                modifier=name if name in HERO_STAT_LINKS else None,
            ),
        )

    # 2. Level-ups (extracted amount × number of level-ups, both from data).
    levelUps = hero.levelUpsReached(level)
    if levelUps:
        for modifier, perLevel in hero.standardLevelUpUpgrades.items():
            if perLevel:
                add(
                    STAT_LINKS.get(modifier, modifier),
                    Contribution(
                        value=perLevel * levelUps,
                        source=f"level-ups: {perLevel:g} x {levelUps}",
                        modifier=modifier,
                    ),
                )

    # 3. Item bonuses: always-on ones, plus "sometimes" ones you switched on.
    wanted = set(switchedOn or [])
    skipped: list[SkippedBonus] = []
    enemySlows: list[Contribution] = []
    for item in items:
        for propName, prop in item.statBonuses().items():
            modifier = prop.providedPropertyType or ""
            value = prop.number or 0.0
            source = f"{item.name} - {propName}"
            if prop.bonusKind != "always":
                bonusId = f"{item.name}: {propName}"
                affectsEnemy = ENEMY_FLAG in (prop.usageFlags or [])
                isOn = bonusId in wanted
                wanted.discard(bonusId)
                if isOn and affectsEnemy and modifier != FIRE_RATE_SLOW:
                    raise ValueError(f"{bonusId} changes the enemy in a way Soulforge can't count yet")
                skipped.append(
                    SkippedBonus(
                        id=bonusId,
                        switchedOn=isOn,
                        affectsEnemy=affectsEnemy,
                        item=item.name,
                        property=propName,
                        modifier=modifier,
                        value=value,
                        kind=prop.bonusKind,
                        reason=prop.conditional or SKIP_REASONS[prop.bonusKind],
                    )
                )
                if not isOn:
                    continue
                source += " (switched on)"
                if affectsEnemy:
                    enemySlows.append(Contribution(value=value, source=source, modifier=modifier))
                    continue
            add(STAT_LINKS.get(modifier, modifier), Contribution(value=value, source=source, modifier=modifier))
    if wanted:
        raise ValueError(f"{sorted(wanted)[0]} isn't a 'sometimes' bonus of an item in this build")

    # 4. Soul-spending bonuses: the highest amount reached in each shop category.
    for category, stat in SPENDING_LINKS.items():
        spent = sum(i.cost for i in items if i.itemSlotType == category and i.itemTier != DRAFT_ONLY_TIER)
        bonus = spendingBonus(hero, category, spent)
        if not bonus:
            continue
        source = f"{spent:,} souls spent on {category} items"
        if category == "vitality":
            base = baseHealth(hero, level)
            source += f": {bonus:g}% of {base:g} base health"
            bonus = base * bonus / 100
        add(stat, Contribution(value=bonus, source=source, label="estimated"))

    # 5. Percent bonuses: swap each percent for the amount it adds.
    def applyPercent(modifier: str, stat: str, base: float, baseName: str) -> None:
        # `pop` removes the percent's own line, so it can't be counted twice.
        for percent in lines.pop(modifier, []):
            add(
                stat,
                Contribution(
                    value=base * percent.value / 100,
                    source=f"{percent.source}: {percent.value:g}% of {base:g} {baseName}",
                    modifier=modifier,
                    label="estimated",
                ),
            )

    def soFar(stat: str) -> float:
        return sum(c.value for c in lines.get(stat, []))

    applyPercent("MODIFIER_VALUE_TECH_POWER_PERCENT", "ETechPower", soFar("ETechPower"), "spirit power")
    applyPercent(
        "MODIFIER_VALUE_STAMINA_REGEN_PER_SECOND_PERCENTAGE",
        "EStaminaRegenPerSecond",
        soFar("EStaminaRegenPerSecond"),
        "stamina regen",
    )
    applyPercent("MODIFIER_VALUE_BASE_HEALTH_PERCENT", "EMaxHealth", baseHealth(hero, level), "base health")
    # Max health must stay last, after everything else that adds health.
    applyPercent("MODIFIER_VALUE_HEALTH_MAX_PERCENT", "EMaxHealth", soFar("EMaxHealth"), "max health")

    # LAST: hero stats that grow with spirit power. Keep this after everything
    # that can add spirit power, because it needs the final total.
    spiritPower = sum(c.value for c in lines.get("ETechPower", []))
    if spiritPower:
        for name, scaling in hero.scalingStats.items():
            if name == "ERoundsPerSecond" and "EFireRate" in hero.scalingStats:
                continue  # Warden: the same bonus written a second way
            add(
                HERO_STAT_LINKS.get(name, name),
                Contribution(
                    value=scaling.scale * spiritPower,
                    source=f"{hero.name} scaling_stats: {scaling.scale:g} x {spiritPower:g} spirit power",
                    modifier=name,
                    label="estimated",
                ),
            )

    return StatSheet(
        hero=hero.name,
        level=level,
        items=[item.name for item in items],
        patchId=gameData.patchId,
        clientVersion=gameData.clientVersion,
        stats={stat: StatLine(stat=stat, contributions=cs) for stat, cs in lines.items()},
        skipped=skipped,
        enemySlows=enemySlows,
        notModelled=NOT_MODELLED,
    )
