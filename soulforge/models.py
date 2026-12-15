"""Strict models for heroes and shop items, built from the REAL snapshot fields.

How to read this file:
- Python names are camelCase (maxHealth); the API uses snake_case (max_health).
  `alias_generator=to_snake` translates between them automatically.
- `extra="forbid"` means: if the API adds or renames a field, loading fails.
  That is on purpose. A failing test is how we find out the data changed.
- Fields we don't use yet are still listed (typed loosely as dict/list/Any),
  so "forbid" works, but we don't pretend to understand them.

Every number these models hold comes straight from game data ("extracted").
Classifying bonuses as always-on or conditional is OUR reading of the data's
own flags; see `ItemProperty.bonusKind`.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_snake

from soulforge.snapshot import Snapshot


class GameModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_snake,
        populate_by_name=True,
        extra="forbid",
        strict=True,
        frozen=True,
    )


# ---------------------------------------------------------------- heroes


class StartingStat(GameModel):
    value: float
    displayStatName: str  # the game's own stat name, e.g. "EMaxHealth"


class LevelInfo(GameModel):
    requiredGold: int  # souls needed to reach this level
    bonusCurrencies: list[str]
    useStandardUpgrade: bool = False  # True: this level grants standardLevelUpUpgrades


class CostBonus(GameModel):
    goldThreshold: int
    bonus: float
    percentOnGraph: float


class ScalingStat(GameModel):
    scalingStat: str
    scale: float


class Hero(GameModel):
    id: int
    className: str
    name: str
    description: dict[str, Any]
    playerSelectable: bool
    disabled: bool
    inDevelopment: bool
    needsTesting: bool
    assignedPlayersOnly: bool
    limitedTesting: bool
    developmentState: str | None = None
    tags: list[Any]
    gunTag: str | None = None
    hideoutRichPresence: str | None = None
    heroType: str | None = None
    gender: str | None = None
    searchName: str
    popularItems: dict[str, Any] | None = None
    prereleaseOnly: bool | None = None
    complexity: int
    skin: int
    images: dict[str, Any]
    models: dict[str, Any]
    colors: dict[str, Any]
    physics: dict[str, Any]
    shopStatDisplay: dict[str, Any]
    statsDisplay: dict[str, Any]
    heroStatsUi: dict[str, Any]
    itemDraftBucketing: dict[str, Any]
    purchaseBonuses: dict[str, Any]
    itemSlotInfo: dict[str, Any]
    items: dict[str, str]  # slot -> class name, e.g. "weapon_primary" -> "citadel_weapon_haze_set"

    # The fields the stat calculator uses:
    startingStats: dict[str, StartingStat]
    levelInfo: dict[str, LevelInfo]  # keys are "1", "2", ...
    standardLevelUpUpgrades: dict[str, float]  # MODIFIER_VALUE_* -> amount per level-up
    scalingStats: dict[str, ScalingStat]
    costBonuses: dict[str, list[CostBonus]]  # "weapon"/"vitality"/"spirit" shop-spend bonuses

    @property
    def isPlayable(self) -> bool:
        return self.playerSelectable and not self.disabled

    @property
    def maxLevel(self) -> int:
        return max(int(level) for level in self.levelInfo)

    def levelUpsReached(self, level: int) -> int:
        """How many standard level-up upgrades a hero has at `level` (counted from data)."""
        if not 1 <= level <= self.maxLevel:
            raise ValueError(f"{self.name}: level must be 1..{self.maxLevel}, got {level}")
        return sum(
            1 for key, info in self.levelInfo.items() if int(key) <= level and info.useStandardUpgrade
        )


# ---------------------------------------------------------------- items


class ScaleFunction(GameModel):
    className: str | None = None  # missing on a few items
    subclassName: str | None = None
    specificStatScaleType: str | None = None
    scalingStats: list[str] | None = None
    statScale: float | None = None
    streetBrawlStatScale: float | None = None


BonusKind = Literal["always", "conditional", "unclassified"]
CONDITIONAL_FLAGS = {"ConditionallyApplied", "ConditionallyEnemyApplied"}
NUMBER_WITH_UNIT = re.compile(r"^\s*([-+]?\d*\.?\d+)\s*([a-z%]*)\s*$")


class ItemProperty(GameModel):
    value: str | float | None = None  # usually text like "210" or "1.75m"
    label: str | None = None
    postvalueLabel: str | None = None
    prefix: str | None = None
    postfix: str | None = None
    cssClass: str | None = None
    icon: str | None = None
    displayUnits: str | None = None
    disableValue: str | float | None = None
    canSetTokenOverride: bool | None = None
    locTokenOverride: str | None = None
    tooltipIsElevated: bool | None = None
    tooltipIsImportant: bool | None = None
    negativeAttribute: bool | None = None
    streetBrawlValue: str | float | None = None
    scaleFunction: ScaleFunction | None = None

    # The fields that decide whether this is a stat bonus:
    providedPropertyType: str | None = None  # the stat it changes, e.g. MODIFIER_VALUE_HEALTH_MAX
    tooltipSection: Literal["innate", "passive", "active"] | None = None
    usageFlags: list[str] | None = None
    conditional: str | None = None  # e.g. "against NPCs"

    @property
    def number(self) -> float | None:
        """The numeric part of `value` ("1.75m" -> 1.75). None if not a number."""
        if isinstance(self.value, float):
            return self.value
        if self.value is None:
            return None
        match = NUMBER_WITH_UNIT.match(self.value)
        return float(match.group(1)) if match else None

    @property
    def isStatBonus(self) -> bool:
        return bool(self.providedPropertyType) and bool(self.number)

    @property
    def bonusKind(self) -> BonusKind:
        """Our reading of the data's own flags (a rule, not game data):

        - "conditional": has a `conditional` note, a Conditionally* usage flag,
          or sits in the tooltip's passive/active section (the triggered effect).
        - "always": sits in the tooltip's "innate" section with none of the above.
        - "unclassified": no tooltip section and no flags; we don't guess.
        """
        if self.conditional or CONDITIONAL_FLAGS & set(self.usageFlags or []):
            return "conditional"
        if self.tooltipSection == "innate":
            return "always"
        if self.tooltipSection in ("passive", "active"):
            return "conditional"
        return "unclassified"


class ShopItem(GameModel):
    """A buyable item. The API calls these "upgrade"; abilities and weapons are separate."""

    type: Literal["upgrade"]
    id: int
    className: str
    name: str
    startTrained: bool
    image: str | None = None
    imageWebp: str | None = None
    shopImage: str | None = None
    shopImageWebp: str | None = None
    heroes: list[Any]
    weaponInfo: dict[str, Any]
    description: dict[str, Any]
    tooltipSections: list[dict[str, Any]]
    upgrades: list[Any] | None = None
    corruptedInfo: dict[str, Any] | None = None
    shopFilters: list[Any] | None = None
    disabledShopFilters: list[Any] | None = None
    updateTime: int | None = None
    imbue: str | None = None

    itemSlotType: Literal["weapon", "vitality", "spirit"]
    itemTier: int = Field(ge=1, le=5)
    cost: int
    shopable: bool
    disabled: bool | None = None
    activation: str
    isActiveItem: bool
    shopVersion: int
    componentItems: list[str] | None = None  # class names of items this one builds from
    properties: dict[str, ItemProperty]

    @property
    def isBuyable(self) -> bool:
        return self.shopable and not self.disabled

    def statBonuses(self) -> dict[str, ItemProperty]:
        return {name: prop for name, prop in self.properties.items() if prop.isStatBonus}


# ---------------------------------------------------------------- loading


class GameData(BaseModel):
    """Parsed heroes and shop items for one patch, looked up by name."""

    model_config = ConfigDict(frozen=True)

    patchId: str
    clientVersion: int | None
    heroes: dict[str, Hero]
    shopItems: dict[str, ShopItem]

    def hero(self, name: str) -> Hero:
        if name not in self.heroes:
            raise KeyError(f"No hero named {name!r} in patch {self.patchId}")
        return self.heroes[name]

    def shopItem(self, name: str) -> ShopItem:
        if name not in self.shopItems:
            raise KeyError(f"No shop item named {name!r} in patch {self.patchId}")
        return self.shopItems[name]


class GameDataChanged(ValueError):
    """The game data no longer matches these models (usually after a game update)."""


def parseGameData(snapshot: Snapshot) -> GameData:
    try:
        heroes = [Hero.model_validate(raw) for raw in snapshot.heroes]
        shopItems = [
            ShopItem.model_validate(raw) for raw in snapshot.items if raw.get("type") == "upgrade"
        ]
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise GameDataChanged(
            f"the game data for '{snapshot.patchId}' has changed shape (probably a game update), "
            f"so Soulforge's code needs updating before it can use it. "
            f"First difference: {error.title} field '{where}': {first['msg']}."
        ) from error
    return GameData(
        patchId=snapshot.patchId,
        clientVersion=snapshot.clientVersion,
        heroes={h.name: h for h in heroes if h.isPlayable},
        shopItems={i.name: i for i in shopItems if i.isBuyable},
    )
