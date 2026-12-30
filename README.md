# Soulforge

Soulforge is a free helper for planning builds in the game **Deadlock**.

You pick a hero, a level, and some items. Soulforge tells you the hero's
stats (health, spirit power, speed and so on), and **shows you exactly
where every number came from**, so you never have to take it on trust.

> **Where it's at:** early days. It adds up a build's stats, works out gun
> and ability damage, and races two guns against each other. Whole fights with
> abilities, healing and guns together are planned but not built yet.

---

## What you can do with it today

- See any hero's starting stats.
- See how those stats grow as the hero levels up.
- Add items and see what they change.
- See which item bonuses were left out because they only work some of the
  time (for example, "only against NPCs").
  Tick one to count it anyway, for example while an active item is running.
- Type how many souls you have and let Soulforge find the build with the most gun
  damage. It looks at gun damage only, not health or abilities, and with lots of
  souls it can suggest more items than you can hold in the game.
- See the bonus you get for spending souls in each shop category.
- See how much damage each ability does, with and without its upgrades.
- Add an upgraded item and the cheaper items it's built from are swapped out
  for you. Point at it to see how many more souls it costs.
- See your gun's damage per second, and race two builds in a duel: how many
  seconds each gun takes to kill the other. Set how far apart they stand and
  how many shots hit the head. Items that care about range or headshots, and
  items that slow the enemy's gun, count here too.

---

## Where the numbers come from

All hero and item numbers are copied automatically from the game's own data,
using the free community website [deadlock-api.com](https://deadlock-api.com).
Nobody types them in by hand, so there's nothing made up.

One thing the game's data doesn't say is which stat you get for spending souls
in each shop category. That comes from the
[Deadlock Wiki](https://deadlock.wiki/Items), whose numbers match the game's.

Each stat Soulforge shows has one of two tags:

| Tag | What it means |
|---|---|
| **extracted** | Taken straight from the game's data. |
| **estimated** | Soulforge had to combine numbers to get this, for example by adding your base health to an item's bonus health, or had to work out a rule the data doesn't spell out. It's our best reading, but it hasn't been checked against the game yet. |

Each time the game updates, you can download a fresh copy of the numbers.
Old copies are kept, so you can compare before and after an update.

---

## Setting it up (one time only)

You need a Windows PC and about 10 minutes. The steps below are typed into
**PowerShell**, a window where you type commands. To open it, press the
Windows key, type `PowerShell`, and press Enter.

**1. Install Python.** Python is the free program Soulforge runs on.
Download it from [python.org/downloads](https://www.python.org/downloads/)
and run the installer. On the first screen, **tick the box that says
"Add python.exe to PATH"**, then click *Install Now*.

**2. Download Soulforge.** On the
[Soulforge GitHub page](https://github.com/afnang/Soulforge), click the green
**Code** button, then **Download ZIP**. Unzip it somewhere easy to find, such
as your Desktop.

**3. Go to the Soulforge folder in PowerShell.** Type `cd ` (with a space
after it), drag the Soulforge folder into the PowerShell window, and press
Enter.

**4. Set up a private space for Soulforge.** This keeps it separate from
everything else on your computer. Copy and paste these two lines one at a
time, pressing Enter after each:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
```

You'll see some text scroll past. When it stops and you can type again,
you're done with setup.

---

## Using it

Every time you open a new PowerShell window, do step 3 above first so
you're in the Soulforge folder.

### 1. Download the latest game numbers

Do this once, then again whenever Deadlock gets an update. Put today's date
after `--patch`; it's just a name for this copy of the data.

```powershell
.venv\Scripts\python scripts\fetchData.py --patch 2026-12-09
```

You need an internet connection for this step, and it takes about a minute.

### 2. Open the Soulforge web page

This is the easiest way to use Soulforge.

```powershell
.venv\Scripts\python scripts\runWebApp.py
```

Your web browser opens Soulforge by itself. If it doesn't, go to
**http://127.0.0.1:8000**. The page only runs on your own computer, so nobody
else can see it.

On the page:

1. **Pick a hero** from the faces on the left, and drag the **Level** slider.
2. **Click items** in the middle to add them to your build. Click again to
   remove one. The tabs switch between Weapon, Vitality and Spirit items.
   Point at an item to see what it gives.
3. **Read your stats** on the right. Click any stat to see exactly where its
   number comes from.

Your build is saved in the web address, so you can bookmark it or send it to
a friend who also runs Soulforge.

When you're finished, go back to PowerShell and press **Ctrl + C** to stop it.

### 3. Look at a hero's stats without the web page

You can also get the same numbers as plain text:

```powershell
.venv\Scripts\python scripts\showStats.py --patch 2026-12-09 --hero Haze --level 10 --items "Extra Health,Monster Rounds"
```

Change the parts to whatever you like:

- `--patch` is the date you used when you downloaded the numbers.
- `--hero` is the hero's name. If it has a space, put it in quotes, like `--hero "Lady Geist"`.
- `--level` is the hero's level, from 1 up to 36.
- `--items` is a list of item names, separated by commas, inside quotes. Leave it out for no items.
- `--stats` is optional. Add it to show only some stats, for example `--stats EMaxHealth,ETechPower`.

You'll see something like this:

```
EMaxHealth = 1310.9  [estimated]
    +695  extracted  Haze starting_stats.max_health
    +315  extracted  level-ups: 35 x 9
    +210  extracted  Extra Health - BonusHealth
    +90.9  estimated  800 souls spent on vitality items: 9% of 1010 base health

Bonuses that only work some of the time:
    Monster Rounds - NonPlayerBonusWeaponPower +25: against NPCs
```

In plain words: Haze starts with **695** health, gains **35** for each of
the **9** level-ups a hero gets by level 10, and Extra Health adds **210**.
Extra Health costs 800 souls, and spending that much on vitality items adds
another 9% of Haze's health before items, which is **90.9**. That makes **1310.9**
in total. Monster Rounds' bonus was left out because it only counts against NPCs.

Stat names use the game's own internal names. A few common ones:

| Name in Soulforge | What it is |
|---|---|
| EMaxHealth | Max health |
| ETechPower | Spirit power |
| EMaxMoveSpeed | Walking speed |
| ESprintSpeed | Extra speed while sprinting |
| EStamina | Stamina (dashes) |
| EOOCHealthRegen | Health regen while out of combat |

### 4. See what's in a downloaded copy of the data (optional)

```powershell
.venv\Scripts\python scripts\inspectSnapshot.py --patch 2026-12-09
```

This lists how many heroes and items were downloaded, and which game version
they came from.

---

## What it doesn't do yet

To keep things honest, Soulforge leaves these out for now instead of guessing:

- Whole fights. The duel is guns only: no abilities, healing or melee.
- How quickly some guns speed up as they fire (McGinnis and Victor). You see
  their starting and top speed, and the duel uses the slower starting speed.
- Ability damage that depends on something other than spirit power. The page
  names anything it leaves out.
- How damage resistances stack when you have several of them. They're
  simply added up for now, which probably isn't how the game does it.
- Some percentage boosts, such as melee damage. Boosts to health, spirit power,
  stamina and guns are counted; the rest are shown on their own line.
- Items that only work in certain situations. These are always listed, and most
  can be ticked to count them.

---

## Something went wrong?

- **"python is not recognized"**: Python isn't installed, or the "Add to
  PATH" box wasn't ticked. Run the Python installer again and tick that box.
- **"No snapshot for patch"**: you haven't downloaded the numbers for that
  date yet, or you typed a different date. Do "Download the latest game
  numbers" first.
- **"No hero named ..." or "No shop item named ..."**: check the spelling
  and capital letters. Names must match the game exactly.
- **"data for ... is already saved"**: you already downloaded the numbers
  under that date. Soulforge keeps old copies on purpose, so use today's
  date. If you really want to replace that copy, add `--overwrite` to the end.
- **"the game data ... has changed shape"**: Deadlock had an update that
  changed how its data is laid out. The download is saved, but Soulforge's
  code needs updating before it can use it.
- **"... is listed more than once"**: an item appears twice in your list.
  Each item can only count once.
- **"port 8000 is busy"**: something else is using that address. Add
  `--port 8001` to the end of the web page command, and go to
  **http://127.0.0.1:8001** instead.
- **The web page has no pictures**: the pictures load from the internet, so
  check your connection. The numbers still work without them.

---

## For people who want to help build it

Run the automatic checks with:

```powershell
.venv\Scripts\python -m pytest
```

The engine code is in the `soulforge` folder, the web page is in `web`, the
commands you run are in `scripts`, and the checks are in `tests`.

---

*Deadlock and everything in it belongs to Valve. Soulforge is a fan project
and isn't connected to Valve. No game art is stored here.*
