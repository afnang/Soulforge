# Soulforge

A theorycrafting and combat simulation platform for Deadlock: hero builds, item
comparison, combat simulation, build optimisation and counter-build analysis.

> Status: Phase 0 (project setup and game-data snapshots). No simulation yet.

## Principles

- **Game numbers live in data files; rules live in code.** A patch changes a file, not the engine.
- **No invented mechanics.** Every number is either taken from game data or clearly labelled as an estimate.
- **Deterministic.** The same build and scenario always give the same result.

## Layout

```
data/       versioned game data, one folder per patch
soulforge/  the engine (calculator and simulator)
scripts/    command-line helpers
tests/      pytest checks
```

## Setup

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## Get game data (needs internet)

```
python scripts/fetchData.py --patch 2026-12-09
python scripts/inspectSnapshot.py --patch 2026-12-09
```

Data comes from the community Deadlock Assets API. Deadlock and its assets belong
to Valve; this project is not affiliated with Valve, and art assets are not stored here.
