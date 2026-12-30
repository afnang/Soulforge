"""Build finder: the items that give the most gun damage per second for a number of souls.

It is an exact search, not a guess. Under the rules below, no other build
within the budget has a higher damage per second.

How it works:
- Only five things about a build change damagePerSecond: weapon damage %, fire
  rate %, spirit power, spirit power %, and the souls spent in each shop category.
- We add items a group at a time. Of all the part-builds that cost the same in
  one category, we drop those that another one matches or beats in every way.
  More of any of these never lowers the damage, so a dropped part-build could
  never have become the best one.
- What is left is compared with a quick score (`_Score`). The winner's real
  number always comes from calculateStats and calculateGun. The tests check
  that the quick score agrees with them.

Our rules (assumptions):
- Only "always" bonuses count, as in the stat calculator.
- Only buyable tier 1-4 items: tier 5 is drafted in Street Brawl.
- A build never has both an item and something it is built from.
- Every item costs its full listed price.
- No limit on how many items you hold. The data has a max_purchases_for_tier
  list ([6, 6, 6] in every category), but it has three numbers for four tiers
  and nothing says what they mean, so we don't guess.
- Damage per second is the normal figure: a gun that speeds up while firing
  counts at its starting speed.
- Equal damage: the cheaper build wins, then the one with fewer items, then
  the one whose names come first in the alphabet.
"""

from __future__ import annotations

from itertools import combinations

from pydantic import BaseModel, ConfigDict

from soulforge.gunStats import BULLET_DAMAGE_FROM_SPIRIT, FIRE_RATE, WEAPON_DAMAGE, GunStat, calculateGun
from soulforge.models import GameData, ShopItem
from soulforge.statCalculator import DRAFT_ONLY_TIER, calculateStats, spendingBonus

MIN_BUDGET = 800  # the cheapest items
MAX_BUDGET = 100_000  # keeps the search quick

LIMITS = [
    "It only looks at gun damage per second: not health, abilities or reloads.",
    'It leaves out "sometimes" bonuses.',
    "The game data doesn't clearly say how many items you can hold, so there is no item limit: "
    "a big budget can give more items than fit in-game.",
]

# The item bonuses that matter, in the order they are kept in `Stats`.
BONUS_ORDER = [WEAPON_DAMAGE, FIRE_RATE, "MODIFIER_VALUE_TECH_POWER", "MODIFIER_VALUE_TECH_POWER_PERCENT"]
Stats = tuple[float, ...]  # one number for each bonus in BONUS_ORDER
Build = tuple[Stats, int, tuple[str, ...]]  # its bonuses, its cost, its item names
Table = dict[int, list[Build]]  # souls spent -> the part-builds worth keeping

NOTHING: Build = ((0.0, 0.0, 0.0, 0.0), 0, ())


class BestBuild(BaseModel):
    model_config = ConfigDict(frozen=True)

    items: list[str]
    totalCost: int
    damagePerSecond: GunStat


class _Score:
    """Damage per second from a build's bonuses, without a full stat sheet. Only used to compare builds."""

    def __init__(self, gameData: GameData, heroName: str, level: int) -> None:
        sheet = calculateStats(gameData, heroName, level)
        gun = calculateGun(gameData, sheet)
        scaling = gameData.hero(heroName).scalingStats
        self.bulletPerSpirit = scaling[BULLET_DAMAGE_FROM_SPIRIT].scale if BULLET_DAMAGE_FROM_SPIRIT in scaling else 0.0
        self.fireRatePerSpirit = scaling["EFireRate"].scale if "EFireRate" in scaling else 0.0
        self.usesSpirit = bool(self.bulletPerSpirit or self.fireRatePerSpirit)
        self.bullet = gun.bulletBeforePercent.value
        self.weaponDamage = sheet.get(WEAPON_DAMAGE)
        self.fireRate = sheet.get(FIRE_RATE)
        self.spirit = sheet.get("ETechPower")
        self.shots = gun.get("bulletsPerShot") * gun.get("shotsPerSecond") / (1 + self.fireRate / 100)

    def __call__(self, stats: Stats) -> float:
        weaponDamage, fireRate, spirit, spiritPercent = stats
        extraSpirit = (self.spirit + spirit) * (1 + spiritPercent / 100) - self.spirit
        bullet = (self.bullet + self.bulletPerSpirit * extraSpirit) * (1 + (self.weaponDamage + weaponDamage) / 100)
        return bullet * self.shots * (1 + (self.fireRate + fireRate + self.fireRatePerSpirit * extraSpirit) / 100)


def partsOf(gameData: GameData, item: ShopItem) -> set[str]:
    """Names of every item this one is built from, including what those are built from."""
    parts = [i for i in gameData.shopItems.values() if i.className in (item.componentItems or [])]
    return {p.name for p in parts}.union(*(partsOf(gameData, p) for p in parts))


def _tieOrder(build: Build) -> tuple:
    return build[1], len(build[2]), sorted(build[2])


def _join(a: Build, b: Build) -> Build:
    return tuple(x + y for x, y in zip(a[0], b[0])), a[1] + b[1], a[2] + b[2]


def _worthKeeping(builds: list[Build]) -> list[Build]:
    """Drops every build that another one matches or beats in all its bonuses."""
    best: dict[Stats, Build] = {}
    for build in builds:
        rival = best.get(build[0])
        if rival is None or _tieOrder(build) < _tieOrder(rival):
            best[build[0]] = build
    kept: list[Build] = []
    for stats in sorted(best, reverse=True):  # a build can only be beaten by one sorted before it
        a, b, c, d = stats
        if not any(k[0][1] >= b and k[0][2] >= c and k[0][3] >= d for k in kept):
            kept.append(best[stats])
    return kept


def _combine(left: Table, right: Table, budget: int) -> Table:
    """Every affordable pairing of the two tables, keeping only what is worth keeping."""
    paired: Table = {}
    for leftCost, leftBuilds in left.items():
        for rightCost, rightBuilds in right.items():
            if leftCost + rightCost <= budget:
                paired.setdefault(leftCost + rightCost, []).extend(_join(a, b) for a in leftBuilds for b in rightBuilds)
    return {cost: _worthKeeping(builds) for cost, builds in paired.items()}


def _groups(names: list[str], parts: dict[str, set[str]]) -> list[list[str]]:
    """Splits items into groups, so items that can't be held together share a group."""
    groups: list[list[str]] = []
    for name in names:
        linked = [g for g in groups if any(other in parts[name] or name in parts[other] for other in g)]
        groups = [g for g in groups if g not in linked] + [[name, *(other for g in linked for other in g)]]
    return groups


def _groupTable(group: list[str], items: dict[str, Build], parts: dict[str, set[str]], budget: int) -> Table:
    """Every allowed pick from one group."""
    picks = [NOTHING]
    for name in group:
        picks += [
            _join(pick, items[name])
            for pick in picks
            if pick[1] + items[name][1] <= budget
            and not any(other in parts[name] or name in parts[other] for other in pick[2])
        ]
    table: Table = {}
    for pick in picks:
        table.setdefault(pick[1], []).append(pick)
    return {cost: _worthKeeping(builds) for cost, builds in table.items()}


def findBestBuild(gameData: GameData, heroName: str, level: int, budget: int) -> BestBuild:
    if not MIN_BUDGET <= budget <= MAX_BUDGET:
        raise ValueError(f"budget must be between {MIN_BUDGET:,} and {MAX_BUDGET:,} souls")
    hero = gameData.hero(heroName)
    score = _Score(gameData, heroName, level)

    # The items that can change this hero's damage per second.
    items: dict[str, Build] = {}
    slots: dict[str, str] = {}
    for item in gameData.shopItems.values():
        if item.itemTier == DRAFT_ONLY_TIER or item.cost > budget:
            continue
        stats = [0.0] * len(BONUS_ORDER)
        for prop in item.statBonuses().values():
            isSpirit = prop.providedPropertyType in BONUS_ORDER[2:]
            if prop.bonusKind == "always" and prop.providedPropertyType in BONUS_ORDER and (score.usesSpirit or not isSpirit):
                stats[BONUS_ORDER.index(prop.providedPropertyType)] += prop.number
        spendingCounts = item.itemSlotType == "weapon" or (item.itemSlotType == "spirit" and score.usesSpirit)
        if any(stats) or spendingCounts:
            items[item.name] = (tuple(stats), item.cost, (item.name,))
            slots[item.name] = item.itemSlotType
    parts = {name: partsOf(gameData, gameData.shopItem(name)) for name in items}

    def categoryTable(category: str, banned: frozenset[str]) -> Table:
        """The best part-builds using one shop category, with its soul-spending bonus added."""
        table: Table = {0: [NOTHING]}
        for group in _groups([n for n in items if slots[n] == category and n not in banned], parts):
            table = _combine(table, _groupTable(group, items, parts, budget), budget)
        for cost, builds in table.items():
            bonus = spendingBonus(hero, category, cost)
            extra = (bonus if category == "weapon" else 0.0, 0.0, bonus if category == "spirit" and score.usesSpirit else 0.0, 0.0)
            table[cost] = [_join(build, (extra, 0, ())) for build in builds]
        return table

    # A few items are built from one in another category. Categories are searched
    # apart, so try each such part both ways: without it, and without its upgrades.
    clashes: dict[str, set[str]] = {}
    for name in items:
        for part in parts[name]:
            if part in items and slots[part] != slots[name]:
                clashes.setdefault(part, set()).add(name)
    tables: dict[tuple[str, frozenset[str]], Table] = {}
    winner, winnerOrder = NOTHING, None
    for count in range(len(clashes) + 1):
        for without in combinations(clashes, count):
            banned = set(without).union(*(clashes[part] for part in clashes if part not in without))
            byCategory = []
            for category in ("weapon", "vitality", "spirit"):
                key = (category, frozenset(n for n in banned if slots[n] == category))
                if key not in tables:
                    tables[key] = categoryTable(*key)
                byCategory.append(tables[key])
            weapon, vitality, spirit = byCategory
            others = [build for builds in _combine(vitality, spirit, budget).values() for build in builds]
            for weaponCost, weaponBuilds in weapon.items():
                affordable = _worthKeeping([b for b in others if weaponCost + b[1] <= budget])
                for build in (_join(a, b) for a in weaponBuilds for b in affordable):
                    # Rounded, so tiny computer rounding differences can't decide a tie.
                    order = (-round(score(build[0]), 9), *_tieOrder(build))
                    if winnerOrder is None or order < winnerOrder:
                        winner, winnerOrder = build, order

    names = sorted(winner[2], key=lambda n: (gameData.shopItem(n).cost, n))
    gun = calculateGun(gameData, calculateStats(gameData, heroName, level, names))
    return BestBuild(items=names, totalCost=winner[1], damagePerSecond=gun.stats["damagePerSecond"])
