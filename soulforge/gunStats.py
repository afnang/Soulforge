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
- Bullet damage = (base + level-up bonus) x (1 + weapon damage % / 100).
- Shots per second = 1 / time between shots; for burst guns, shots in a burst
  divided by (time between bursts + shots in a burst x time between them in
  the burst), the same way the data source counts it. Fire rate % multiplies it.
- Magazine = magazine size x (1 + ammo % / 100), not rounded (rounding unknown).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from soulforge.models import GameData, WeaponInfo
from soulforge.statCalculator import Contribution, Label, StatSheet

BULLET_DAMAGE_FROM_LEVEL = "MODIFIER_VALUE_BASE_BULLET_DAMAGE_FROM_LEVEL"
WEAPON_DAMAGE = "MODIFIER_VALUE_WEAPON_DAMAGE_INCREASE"
FIRE_RATE = "MODIFIER_VALUE_FIRE_RATE"
AMMO = "MODIFIER_VALUE_AMMO_CLIP_SIZE_PERCENT"

GUN_NOT_MODELLED = [
    "DPS including reloads: the data source adds an extra 0.25 s to every reload, which the game data doesn't explain",
    "reload speed bonuses (MODIFIER_VALUE_RELOAD_SPEED): the data doesn't say how they change reload time",
    "headshots and damage falloff over distance",
]

SPECIAL_GUN_NOTES = {
    "spinsUp": "This gun speeds up while you hold the trigger. Soulforge uses its listed fire rate.",
    "isSemiAuto": "This gun is semi-automatic: real fire rate depends on how fast you click.",
    "reloadSingleBullets": "This gun reloads one bullet at a time. Reload time is shown as listed.",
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
    damagePercent, damageInputs = itemPercent(WEAPON_DAMAGE)
    inputs = [gunNumber("bullet_damage", base)]
    formula = f"{base:g} base"
    if fromLevels:
        inputs.append(
            Contribution(value=fromLevels, source=f"level-ups: {perLevel:g} x {levelUps}", modifier=BULLET_DAMAGE_FROM_LEVEL)
        )
        formula = f"({formula} + {fromLevels:g} from levels)"
    if damagePercent:
        inputs += damageInputs
        formula += f" x (1 + {damagePercent:g}% weapon damage)"
    bulletDamage = (base + fromLevels) * (1 + damagePercent / 100)
    put("bulletDamage", bulletDamage, formula, inputs, bool(fromLevels or damagePercent))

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
    magazine = info.clipSize * (1 + ammoPercent / 100)
    put(
        "magazine",
        magazine,
        f"{info.clipSize} x (1 + {ammoPercent:g}% ammo)" if ammoPercent else f"{info.clipSize} (from the gun)",
        [gunNumber("clip_size", info.clipSize)] + ammoInputs,
        bool(ammoPercent),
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
        stats["bulletDamage"].label == "estimated" or bool(ammoPercent),
    )

    # Reload time (reload bonuses not applied: see GUN_NOT_MODELLED)
    if info.reloadDuration is not None:
        put(
            "reloadTime",
            info.reloadDuration,
            f"{info.reloadDuration:g} s (from the gun)",
            [gunNumber("reload_duration", info.reloadDuration)],
            False,
        )

    notes = [note for flag, note in SPECIAL_GUN_NOTES.items() if getattr(info, flag)]
    return GunSheet(gunName=gun.name, stats=stats, notes=notes, notModelled=GUN_NOT_MODELLED)
