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


def readNumber(value: str | float | None) -> float | None:
    """The numeric part of a data value ("1.75m" -> 1.75). None if not a number."""
    if isinstance(value, float):
        return value
    if value is None:
        return None
    match = NUMBER_WITH_UNIT.match(value)
    return float(match.group(1)) if match else None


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
        return readNumber(self.value)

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


# ---------------------------------------------------------------- weapons


class WeaponInfo(GameModel):
    """A gun's numbers. Most guns have every field; a few special weapons don't."""

    # Used by the calculator (all extracted):
    bulletDamage: float | None = None
    bullets: int | None = None  # bullets fired per shot (shotguns fire several)
    burstShotCount: int | None = None  # shots per trigger pull
    cycleTime: float | None = None  # seconds between shots (or between bursts)
    intraBurstCycleTime: float | None = None  # seconds between shots inside a burst
    clipSize: int | None = None
    reloadDuration: float | None = None

    # Special firing mechanics we don't model yet (the page warns about them):
    spinsUp: bool | None = None
    isSemiAuto: bool | None = None
    reloadSingleBullets: bool | None = None

    # The data source's own calculated figures (tests compare ours to these):
    shotsPerSecond: float | None = None
    shotsPerSecondWithReload: float | None = None
    bulletsPerSecond: float | None = None
    bulletsPerSecondWithReload: float | None = None
    damagePerSecond: float | None = None
    damagePerSecondWithReload: float | None = None
    damagePerShot: float | None = None
    damagePerMagazine: float | None = None

    # Everything else, listed so a new or renamed field is noticed:
    canZoom: bool | None = None
    bulletGravityScale: float | None = None
    bulletInheritShooterVelocityScale: float | None = None
    bulletLifetime: float | None = None
    bulletRadius: float | None = None
    bulletRadiusVsWorld: float | None = None
    bulletReflectAmount: float | None = None
    bulletReflectScale: float | None = None
    bulletWhizDistance: float | None = None
    bulletSpeed: float | None = None
    bulletSpeedCurve: dict[str, Any] | None = None
    bulletHandlerType: str | None = None
    critBonusAgainstNpcs: float | None = None
    critBonusEnd: float | None = None
    critBonusEndRange: float | None = None
    critBonusStart: float | None = None
    critBonusStartRange: float | None = None
    damageFalloffBias: float | None = None
    damageFalloffEndRange: float | None = None
    damageFalloffEndScale: float | None = None
    damageFalloffStartRange: float | None = None
    damageFalloffStartScale: float | None = None
    horizontalPunch: float | None = None
    verticalPunch: float | None = None
    range: float | None = None
    recoilRecoverySpeed: float | None = None
    recoilRecoveryDelayFactor: float | None = None
    recoilShotIndexRecoveryTimeFactor: float | None = None
    recoilSpeed: float | None = None
    recoilSeed: float | None = None
    horizontalRecoil: dict[str, Any] | None = None
    verticalRecoil: dict[str, Any] | None = None
    recycleTime: float | None = None
    reloadMoveSpeed: float | None = None
    reloadSingleBulletsInitialDelay: float | None = None
    reloadSingleBulletsAllowCancel: bool | None = None
    scatterYawScale: float | None = None
    shootMoveSpeedPercent: float | None = None
    shootSpreadPenaltyDecay: float | None = None
    shootSpreadPenaltyDecayDelay: float | None = None
    shootSpreadPenaltyPerShot: float | None = None
    shootingUpSpreadPenalty: float | None = None
    aimingShotSpreadPenalty: list[float] | None = None
    standingShotSpreadPenalty: list[float] | None = None
    spread: float | None = None
    standingSpread: float | None = None
    zoomFov: float | None = None
    zoomMoveSpeedPercent: float | None = None
    maxSpinCycleTime: float | None = None
    spinIncreaseRate: float | None = None
    spinDecayRate: float | None = None
    semiAutoCycleRate: float | None = None


class Weapon(GameModel):
    type: Literal["weapon"]
    id: int
    className: str
    name: str
    startTrained: bool
    image: str | None = None
    imageWebp: str | None = None
    heroes: list[Any]
    hero: int | None = None
    properties: dict[str, ItemProperty]
    weaponInfo: WeaponInfo
    useCustomCrosshairSettings: bool | None = None
    customCrosshairSettings: dict[str, Any] | None = None
    crosshairCssClass: str | None = None
    updateTime: int | None = None


# ---------------------------------------------------------------- abilities


class AbilityProperty(ItemProperty):
    requiredUpgradeBits: list[str] | None = None  # only works once some upgrade is bought


class PropertyUpgrade(GameModel):
    name: str  # the property it changes, e.g. "DPS"
    bonus: str | float
    scaleStatFilter: str | None = None  # the stat whose scaling it changes
    upgradeType: Literal["EAddToBase", "EAddToScale", "EMultiplyBase", "EMultiplyScale"] | None = None


class AbilityTier(GameModel):
    propertyUpgrades: list[PropertyUpgrade]


class Ability(GameModel):
    """One of a hero's four signature abilities."""

    type: Literal["ability"]
    id: int
    className: str
    name: str
    startTrained: bool
    image: str | None = None
    imageWebp: str | None = None
    hero: int | None = None
    heroes: list[Any]
    updateTime: int | None = None
    weaponInfo: dict[str, Any]
    behaviours: list[Any] | None = None
    description: dict[str, Any]
    tooltipDetails: dict[str, Any]
    abilityType: str
    bossDamageScale: float
    grantAmmoOnCast: bool | None = None
    dependentAbilities: dict[str, Any] | None = None
    videos: dict[str, Any] | None = None

    properties: dict[str, AbilityProperty]
    upgrades: list[AbilityTier]  # tier 1, 2, 3


# ---------------------------------------------------------------- loading


SIGNATURE_SLOTS = ["signature1", "signature2", "signature3", "signature4"]


class GameData(BaseModel):
    """Parsed heroes, shop items, guns and abilities for one patch."""

    model_config = ConfigDict(frozen=True)

    patchId: str
    clientVersion: int | None
    heroes: dict[str, Hero]
    shopItems: dict[str, ShopItem]
    weapons: dict[str, Weapon]  # by class name, e.g. "citadel_weapon_haze_set"
    abilities: dict[str, Ability]  # by class name; only playable heroes' signature abilities

    def heroGun(self, hero: Hero) -> Weapon:
        className = hero.items.get("weapon_primary", "")
        if className not in self.weapons:
            raise KeyError(f"No gun found for {hero.name} in patch {self.patchId}")
        return self.weapons[className]

    def heroAbilities(self, hero: Hero) -> list[Ability]:
        classNames = [hero.items.get(slot, "") for slot in SIGNATURE_SLOTS]
        if any(className not in self.abilities for className in classNames):
            raise KeyError(f"Missing abilities for {hero.name} in patch {self.patchId}")
        return [self.abilities[className] for className in classNames]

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
        weapons = [Weapon.model_validate(raw) for raw in snapshot.items if raw.get("type") == "weapon"]
        signatures = {h.items.get(slot) for h in heroes if h.isPlayable for slot in SIGNATURE_SLOTS}
        abilities = [
            Ability.model_validate(raw)
            for raw in snapshot.items
            if raw.get("type") == "ability" and raw.get("class_name") in signatures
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
        weapons={w.className: w for w in weapons},
        abilities={a.className: a for a in abilities},
    )
