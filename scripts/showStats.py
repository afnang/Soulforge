"""Show a hero's final stats for a build, with where every number came from.

    python scripts/showStats.py --patch 2026-12-09 --hero Haze --level 10 --items "Extra Health,Extended Magazine"
    python scripts/showStats.py --patch 2026-12-09 --hero Haze --stats EMaxHealth,ETechPower
"""

from __future__ import annotations

import argparse
import sys

from soulforge.abilityStats import calculateAbilities
from soulforge.gunStats import calculateGun
from soulforge.models import parseGameData
from soulforge.snapshot import loadSnapshot
from soulforge.statCalculator import calculateStats


def splitList(text: str | None) -> list[str]:
    return [part.strip() for part in (text or "").split(",") if part.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patch", required=True)
    parser.add_argument("--hero", required=True)
    parser.add_argument("--level", type=int, default=1)
    parser.add_argument("--items", help="comma-separated item names")
    parser.add_argument("--stats", help="comma-separated stat names to show (default: all)")
    args = parser.parse_args()

    try:
        gameData = parseGameData(loadSnapshot(args.patch))
        sheet = calculateStats(gameData, args.hero, args.level, splitList(args.items))
        gun = calculateGun(gameData, sheet)
        abilities = calculateAbilities(gameData, sheet)
    except (FileNotFoundError, KeyError, ValueError) as error:
        # Show a short, plain message instead of a long error report.
        message = error.args[0] if error.args else str(error)
        sys.exit(f"Problem: {message}")
    print(sheet.explain(splitList(args.stats) or None))
    if not args.stats:  # the gun and ability sections, unless only some stats were asked for
        print("\n" + gun.explain())
        for ability in abilities:
            print("\n" + ability.explain())


if __name__ == "__main__":
    main()
