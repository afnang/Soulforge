"""Gun stats and damage per second (DPS) for a hero's build.

The gun numbers (bullet damage, time between shots, magazine size, reload
time) are extracted from game data. Each result below shows the inputs it
used and the sum it did, so it can be checked by hand.

Labels:
- "extracted": no level-ups or items change it. These base figures match the
  data source's own calculated fields (shots_per_second, damage_per_second,
  damage_per_magazine); the tests check that for every hero.
- "estimated": level-ups or item bonuses changed it, using OUR rules below,
  which are not yet checked in-game.

Our rules (assumptions until checked in-game):
- Bullet damage = (base + level-up bonus + spirit power bonus) x (1 + weapon damage % / 100).
- Shots per second = 1 / time between shots; for burst guns, shots in a burst
  divided by (time between bursts + shots in a burst x time between them in
  the burst), the same way the data source counts it. Fire rate % multiplies it.
- Magazine = (magazine size + spirit power bonus) x (1 + ammo % / 100), not
  rounded (rounding unknown). The bonus goes in BEFORE the ammo %, like bullet
  damage; the data doesn't say which order the game uses.
- The spirit power bonuses are the stat sheet's EBulletDamage and EClipSize
  lines. Only a few heroes have them (see statCalculator).
- Guns that reload one bullet at a time (reload_single_bullets): a full reload
  = initial delay + whole bullets in the magazine x reload_duration (per bullet).
- Time to kill (one gun against one build, every bullet hitting): damage per
  shot is cut by the target's bullet resist %, the first shot is fired at
  0 s, and each reload takes the listed reload time. Only whole magazines
  count. Healing is ignored.
- Distance: 39.37 game units = 1 m (the listed ranges are whole metres that
  way). Damage falls in a straight line between the gun's two drop-off ranges.
- Headshots: a headshot does crit_bonus_start x the damage. The target's
  crit_damage_received_scale shrinks only the extra part, or a headshot on
  Seven (0.45) would hurt less than a body shot. A headshot % is averaged
  over every shot, so there is no luck involved.
- Fire rate slows (duel only): the target's switched-on slows work for the
  whole duel. Slows add up and are taken off the attacker's fire rate bonus:
  base shots per second x (1 + (fire rate % - slow %) / 100). The data doesn't
  say how they combine, so we add them like other bonuses. Reload time is unchanged.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict

from soulforge.models import GameData, WeaponInfo
from soulforge.statCalculator import Contribution, Label, StatSheet

BULLET_DAMAGE_FROM_LEVEL = "MODIFIER_VALUE_BASE_BULLET_DAMAGE_FROM_LEVEL"
BULLET_DAMAGE_FROM_SPIRIT = "EBulletDamage"
MAGAZINE_FROM_SPIRIT = "EClipSize"
WEAPON_DAMAGE = "MODIFIER_VALUE_WEAPON_DAMAGE_INCREASE"
FIRE_RATE = "MODIFIER_VALUE_FIRE_RATE"
AMMO = "MODIFIER_VALUE_AMMO_CLIP_SIZE_PERCENT"
BULLET_RESIST = "MODIFIER_VALUE_BULLET_ARMOR_DAMAGE_RESIST"
UNITS_PER_METRE = 39.37

GUN_NOT_MODELLED = [
    "DPS including reloads: the data source adds an extra 0.25 s to every reload, which the game data doesn't explain",
    "reload speed bonuses (MODIFIER_VALUE_RELOAD_SPEED): the data doesn't say how they change reload time",
    "distance and headshots only count in the duel, not in damage per second",
    "attack range bonuses (e.g. Long Range): the data doesn't say if they also move the damage drop-off",
    "special headshot effects from items (e.g. Headshot Booster)",
]

SPECIAL_GUN_NOTES = {
    "spinsUp": "This gun speeds up while you hold the trigger. Soulforge uses its listed fire rate.",
    "isSemiAuto": "This gun is semi-automatic: real fire rate depends on how fast you click.",
    "reloadSingleBullets": "This gun reloads one bullet at a time. Reload time is for refilling an empty magazine.",
}


class GunStat(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    value: float
    label: Label
    formula: str  # the sum, written out with real numbers
    inputs: list[Contribution]  # every number the sum used, with where it came from


class GunSheet(BaseModel):
    model_config = ConfigDict(frozen=True)

    gunName: str
    weapon: WeaponInfo
    stats: dict[str, GunStat]
    notes: list[str]
    notModelled: list[str]

    def get(self, key: str) -> float:
        return self.stats[key].value

    def explain(self) -> str:
        out = [f"Gun: {self.gunName}"]
        for stat in self.stats.values():
            out.append(f"{stat.key} = {stat.value:g}  [{stat.label}]")
            out.append(f"    = {stat.formula}")
            for c in stat.inputs:
                out.append(f"    {c.value:g}  {c.label}  {c.source}")
        out += [f"Note: {note}" for note in self.notes]
        return "\n".join(out)


def _baseShotsPerSecond(info: WeaponInfo) -> tuple[float, str]:
    burst = info.burstShotCount or 1
    if burst <= 1:
        return 1 / info.cycleTime, f"1 / {info.cycleTime:g} s"
    seconds = info.cycleTime + burst * info.intraBurstCycleTime
    return burst / seconds, f"{burst} / ({info.cycleTime:g} + {burst} x {info.intraBurstCycleTime:g}) s"


def calculateGun(gameData: GameData, sheet: StatSheet) -> GunSheet:
    hero = gameData.hero(sheet.hero)
    gun = gameData.heroGun(hero)
    info = gun.weaponInfo
    if info.bulletDamage is None or info.cycleTime is None or info.clipSize is None:
        raise ValueError(f"{gun.name} has no gun numbers in this data")

    # Reads one stat sheet line: a percent, or a flat amount for the two FROM_SPIRIT lines.
    def itemPercent(modifier: str) -> tuple[float, list[Contribution]]:
        line = sheet.stats.get(modifier)
        return (line.total, list(line.contributions)) if line else (0.0, [])

    def gunNumber(field: str, value: float) -> Contribution:
        return Contribution(value=value, source=f"{gun.name} {field}")

    stats: dict[str, GunStat] = {}

    def put(key: str, value: float, formula: str, inputs: list[Contribution], changed: bool) -> None:
        stats[key] = GunStat(
            key=key, value=value, label="estimated" if changed else "extracted", formula=formula, inputs=inputs
        )

    # Bullet damage
    base = info.bulletDamage
    levelUps = hero.levelUpsReached(sheet.level)
    perLevel = hero.standardLevelUpUpgrades.get(BULLET_DAMAGE_FROM_LEVEL, 0.0)
    fromLevels = perLevel * levelUps
    fromSpirit, spiritInputs = itemPercent(BULLET_DAMAGE_FROM_SPIRIT)
    damagePercent, damageInputs = itemPercent(WEAPON_DAMAGE)
    inputs = [gunNumber("bullet_damage", base)]
    formula = f"{base:g} base"
    if fromLevels:
        inputs.append(
            Contribution(value=fromLevels, source=f"level-ups: {perLevel:g} x {levelUps}", modifier=BULLET_DAMAGE_FROM_LEVEL)
        )
        formula += f" + {fromLevels:g} from levels"
    if fromSpirit:
        inputs += spiritInputs
        formula += f" + {fromSpirit:g} from spirit power"
    if fromLevels or fromSpirit:
        formula = f"({formula})"
    if damagePercent:
        inputs += damageInputs
        formula += f" x (1 + {damagePercent:g}% weapon damage)"
    bulletDamage = (base + fromLevels + fromSpirit) * (1 + damagePercent / 100)
    put("bulletDamage", bulletDamage, formula, inputs, bool(fromLevels or fromSpirit or damagePercent))

    # Bullets per shot
    pellets = info.bullets or 1
    put("bulletsPerShot", pellets, f"{pellets} (from the gun)", [gunNumber("bullets", pellets)], False)

    # Shots per second
    baseRate, rateFormula = _baseShotsPerSecond(info)
    fireRatePercent, fireRateInputs = itemPercent(FIRE_RATE)
    inputs = [gunNumber("cycle_time", info.cycleTime)]
    if (info.burstShotCount or 1) > 1:
        inputs += [
            gunNumber("burst_shot_count", info.burstShotCount),
            gunNumber("intra_burst_cycle_time", info.intraBurstCycleTime),
        ]
    if fireRatePercent:
        inputs += fireRateInputs
        rateFormula = f"({rateFormula}) x (1 + {fireRatePercent:g}% fire rate)"
    shotsPerSecond = baseRate * (1 + fireRatePercent / 100)
    put("shotsPerSecond", shotsPerSecond, rateFormula, inputs, bool(fireRatePercent))

    # Damage per second
    damageChanged = stats["bulletDamage"].label == "estimated" or stats["shotsPerSecond"].label == "estimated"
    dps = bulletDamage * pellets * shotsPerSecond
    put(
        "damagePerSecond",
        dps,
        f"{bulletDamage:.4g} bullet damage x {pellets} bullets per shot x {shotsPerSecond:.4g} shots per second",
        [
            Contribution(value=bulletDamage, source="bullet damage (above)", label=stats["bulletDamage"].label),
            Contribution(value=pellets, source="bullets per shot (above)"),
            Contribution(value=shotsPerSecond, source="shots per second (above)", label=stats["shotsPerSecond"].label),
        ],
        damageChanged,
    )

    # Magazine
    ammoPercent, ammoInputs = itemPercent(AMMO)
    fromSpirit, spiritInputs = itemPercent(MAGAZINE_FROM_SPIRIT)
    magazine = (info.clipSize + fromSpirit) * (1 + ammoPercent / 100)
    formula = f"({info.clipSize} base + {fromSpirit:g} from spirit power)" if fromSpirit else f"{info.clipSize}"
    if ammoPercent:
        formula += f" x (1 + {ammoPercent:g}% ammo)"
    elif not fromSpirit:
        formula += " (from the gun)"
    put(
        "magazine",
        magazine,
        formula,
        [gunNumber("clip_size", info.clipSize)] + spiritInputs + ammoInputs,
        bool(fromSpirit or ammoPercent),
    )

    # Damage per magazine
    put(
        "damagePerMagazine",
        bulletDamage * pellets * magazine,
        f"{bulletDamage:.4g} bullet damage x {pellets} bullets per shot x {magazine:g} shots",
        [
            Contribution(value=bulletDamage, source="bullet damage (above)", label=stats["bulletDamage"].label),
            Contribution(value=pellets, source="bullets per shot (above)"),
            Contribution(value=magazine, source="magazine (above)", label=stats["magazine"].label),
        ],
        stats["bulletDamage"].label == "estimated" or stats["magazine"].label == "estimated",
    )

    # Reload time (reload bonuses not applied: see GUN_NOT_MODELLED)
    if info.reloadSingleBullets and info.reloadDuration is not None:
        delay = info.reloadSingleBulletsInitialDelay or 0.0
        shells = math.floor(magazine)
        put(
            "reloadTime",
            delay + shells * info.reloadDuration,
            f"{delay:g} s to start + {shells} bullets x {info.reloadDuration:g} s each",
            [
                gunNumber("reload_single_bullets_initial_delay", delay),
                Contribution(value=shells, source="magazine (above, whole bullets)", label=stats["magazine"].label),
                gunNumber("reload_duration (per bullet)", info.reloadDuration),
            ],
            True,  # our reading of the two fields, not checked in-game
        )
    elif info.reloadDuration is not None:
        put(
            "reloadTime",
            info.reloadDuration,
            f"{info.reloadDuration:g} s (from the gun)",
            [gunNumber("reload_duration", info.reloadDuration)],
            False,
        )

    notes = [note for flag, note in SPECIAL_GUN_NOTES.items() if getattr(info, flag)]
    return GunSheet(gunName=gun.name, weapon=info, stats=stats, notes=notes, notModelled=GUN_NOT_MODELLED)


def damageAtDistance(weapon: WeaponInfo, metres: float) -> float:
    """The share of damage left at this distance (1 = all of it)."""
    units = metres * UNITS_PER_METRE
    start, end = weapon.damageFalloffStartRange, weapon.damageFalloffEndRange
    if units <= start:
        return weapon.damageFalloffStartScale
    if units >= end:
        return weapon.damageFalloffEndScale
    # shortcut: straight line, right only while damage_falloff_bias is 0.5 (it is for every hero's gun)
    lost = weapon.damageFalloffStartScale - weapon.damageFalloffEndScale
    return weapon.damageFalloffStartScale - lost * (units - start) / (end - start)


def reachMetres(weapon: WeaponInfo) -> float:
    """How far a bullet goes: its listed range, or less if it runs out of flight time first."""
    return min(weapon.range, weapon.bulletSpeed * weapon.bulletLifetime) / UNITS_PER_METRE


def timeToKill(attacker: GunSheet, defender: StatSheet, distance: float = 0, headshots: float = 0) -> GunStat:
    """Seconds for the attacker's gun to take the defender from full health to 0.

    `distance` is in metres, `headshots` is the % of shots that hit the head."""
    if not 0 <= distance <= 1000:
        raise ValueError("distance must be between 0 and 1000 metres")
    if not 0 <= headshots <= 100:
        raise ValueError("headshots must be between 0 and 100%")
    health = defender.get("EMaxHealth")
    resist = defender.get(BULLET_RESIST)
    if resist >= 100:
        raise ValueError(f"{defender.hero} has {resist:g}% bullet resist, so bullets do no damage")
    bullet = attacker.stats["bulletDamage"]
    pellets = attacker.get("bulletsPerShot")
    rate = attacker.get("shotsPerSecond")
    slow = sum(c.value for c in defender.enemySlows)
    rateText, slowInputs = "shots per second", []
    if slow:
        baseRate = _baseShotsPerSecond(attacker.weapon)[0]
        rate -= baseRate * slow / 100  # same as taking the slow off the fire rate bonus
        if rate <= 0:
            raise ValueError(f"{defender.hero}'s {slow:g}% fire rate slow stops {attacker.gunName} from firing")
        rateText += f" (after {slow:g}% fire rate slow)"
        slowInputs = [
            Contribution(value=baseRate, source=f"{attacker.gunName} shots per second before any bonus or slow"),
            *defender.enemySlows,
        ]
    reload = attacker.get("reloadTime")
    weapon = attacker.weapon
    left = damageAtDistance(weapon, distance)
    extra = (weapon.critBonusStart - 1) * defender.get("ECritDamageReceivedScale")
    perShot = bullet.value * pellets * (1 - resist / 100) * left * (1 + extra * headshots / 100)
    shots = max(1, math.ceil(health / perShot))  # a kill always takes at least one shot
    magazine = max(1, math.floor(attacker.get("magazine")))
    reloads = math.ceil(shots / magazine) - 1
    seconds = (shots - 1) / rate + reloads * reload

    def fromLine(stat: str, what: str) -> Contribution:
        line = defender.stats.get(stat)
        return Contribution(
            value=line.total if line else 0.0,
            source=f"{defender.hero} {what}",
            label=line.label if line else "extracted",
        )

    cuts = [f"{resist:g}% bullet resist"]
    extraInputs = []
    if distance:
        cuts.append(f"{left:.0%} damage left at {distance:g} m")
        extraInputs += [
            Contribution(value=weapon.damageFalloffStartRange, source=f"{attacker.gunName} drop-off starts (39.37 = 1 m)"),
            Contribution(value=weapon.damageFalloffEndRange, source=f"{attacker.gunName} drop-off ends (39.37 = 1 m)"),
            Contribution(value=weapon.damageFalloffEndScale, source=f"{attacker.gunName} damage left after drop-off"),
        ]
    if headshots:
        cuts.append(f"{headshots:g}% headshots at x{1 + extra:.4g}")
        extraInputs += [
            Contribution(value=weapon.critBonusStart, source=f"{attacker.gunName} headshot damage"),
            fromLine("ECritDamageReceivedScale", "headshot damage taken"),
        ]

    return GunStat(
        key="timeToKill",
        value=seconds,
        label="estimated",
        formula=(
            f"{shots} shots of {perShot:.4g} damage ({', '.join(cuts)}) for {health:g} health: "
            f"({shots} - 1) / {rate:.4g} {rateText} + {reloads} reloads x {reload:g} s"
        ),
        inputs=[
            Contribution(value=bullet.value, source=f"{attacker.gunName} bullet damage", label=bullet.label),
            Contribution(value=pellets, source=f"{attacker.gunName} bullets per shot"),
            Contribution(value=attacker.get("shotsPerSecond"), source=f"{attacker.gunName} shots per second", label=attacker.stats["shotsPerSecond"].label),
            Contribution(value=magazine, source=f"{attacker.gunName} magazine (whole shots)", label=attacker.stats["magazine"].label),
            Contribution(value=reload, source=f"{attacker.gunName} reload time"),
            fromLine("EMaxHealth", "max health"),
            fromLine(BULLET_RESIST, "bullet resist %"),
            *extraInputs,
            *slowInputs,
        ],
    )
