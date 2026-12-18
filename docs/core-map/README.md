# CoA core-edit map (step 1)

This is the map of everything the Conquest of Azeroth (CoA) classes depend on in
[azerothcore-wotlk-coa](https://github.com/Brytenwally/azerothcore-wotlk-coa). It says which parts must go into the
FTA core ([AzerothCore_FTA](https://github.com/Brytenwally/AzerothCore_FTA)) as edits or hooks, and which parts can
live in this repository. It was made on 2026-12-18 from azerothcore-wotlk-coa `3cfe3673`.

## How it was measured

Both cores are AzerothCore 17.0.0-dev with their own changes on top. To separate those changes from upstream, each
core was matched against the upstream AzerothCore commit with the most identical source files:

| Core | Upstream base | Date |
|---|---|---|
| azerothcore-wotlk-coa | `14027733` (azerothcore/azerothcore-wotlk) | 2026-08-25 |
| AzerothCore_FTA | `e7cb2f87` | 2026-08-11 |

The two bases are two weeks apart, so upstream drift between them is small. Every number below is CoA compared with
its own base, so it counts only CoA's changes.

## The numbers

| What | Files | Lines added |
|---|---|---|
| CoA library, `src/server/coa/` (new) | 851 | ~257,000 |
| Other new files in the core (outside `src/server/coa`) | 173 | see `added-core-files.txt` |
| Edited upstream files | 402 | 27,328 |
| New script hooks CoA added | 106 (94 missing in FTA) | see `hooks.txt` |

The edited upstream files, by area (`core-edits.csv` has every file):

| Area | Files | Lines added | Lines that call CoA code | Also edited by FTA/NPCBots |
|---|---|---|---|---|
| Engine (Unit, Player, Spell, auras, maps, handlers...) | 233 | 18,304 | 784 | 126 |
| Content scripts (instances, zones, events) | 79 | 2,994 | 49 | 25 |
| Infrastructure (auth, DB updater, sockets, tools, tests) | 29 | 3,082 | 31 | 3 |
| Script hooks (`Scripting/`) | 22 | 1,414 | 14 | 13 |
| Command and spell scripts | 28 | 1,016 | 40 | 16 |
| Class identity (class enum, DBC formats) | 11 | 518 | 128 | 6 |

"Also edited by FTA/NPCBots" is where a port has to merge by hand instead of copying.

## How CoA is built

- `src/server/coa/` is one static library, `coa`, linked into `worldserver`. Most of it plugs into the core through
  script hooks (`PlayerScript`, `UnitScript`, `AllSpellScript`, spell and aura scripts), so it can be moved into this
  repository as its own library or module.
- The rest of CoA is direct edits inside upstream files. Only 784 of the 18,304 added engine lines name a CoA
  symbol. The others are behaviour changes made in place (spell formulas, stat code, aura handling, bug fixes).
  Those are the expensive part: each one has to be read to decide whether a class needs it.
- The heaviest engine files are `Unit.cpp` (+2,539), `Player.cpp` (+1,884), `SpellEffects.cpp` (+1,247),
  `SpellMgr.cpp` (+624), `Spell.cpp` (+596), `Creature.cpp` (+496), `SpellAuraEffects.cpp` (+463),
  `SpellInfo.cpp` (+443) and `ObjectMgr.cpp` (+410). All of them are also edited by NPCBots in FTA.

## What goes where

### 1. Into AzerothCore_FTA (core edits)

**Class identity**, needed before any class works:
- `SharedDefines.h`: the class enum grows from 12 to 33 (CoA classes 12 to 32; CoA's Hero, 10, is not ported), `MAX_CLASSES`
  = 33, `IsAscensionClass()`, a base-class mapping (Barbarian counts as Rogue, Witch Doctor as Shaman, and so on),
  and class masks. Every array sized by `MAX_CLASSES` grows with it.
- `DBCfmt.h` / `DBCStructure.h`: `SpellEntryfmt` reads two more columns (`StancesHigh` and `StancesNotHigh`, forms 33
  to 64). `EmotesTextSound.dbc` and `SpellAffect.dbc` are loaded (FTA lacks both), and `CreatureDisplayInfoExtra`
  reads its item display columns. FTA already loads `CharSections.dbc`, with a different column layout from CoA's. These formats must match your client's DBCs exactly, or
  the server stops at startup.
- `DBCStores.cpp`: the new stores and lookups.

**Script hooks**: the 94 hooks in `hooks.txt` marked "missing in FTA" (63 `PlayerScript`, 17 `UnitScript`,
12 `AllSpellScript`, and a few others). Adding a hook is mechanical: declare it, add the `ScriptMgr` call and call
it at the right point in the engine. The call sites are in the engine edits.

**Engine edits that classes need**: picked per class from `core-edits.csv`, starting with the lines that call CoA
code.

### 2. Into COA-classes-FTA (this repository)

The CoA library, split by a first pass on file names (`coa-library.txt`):

| Group | Files | Lines |
|---|---|---|
| Per-class code (21 classes) | 287 | ~77,000 |
| Shared class layer (talents, resources, tuning, spell data, dummy-effect fixes, summons) | 100 | ~52,000 |
| Other CoA systems | 295 | ~128,000 |

Per class, from the smallest (Barbarian, 5 files, 1,885 lines) to the largest (Primalist, 73 files, 7,415 lines).
The Barbarian library files only include each other, plus one CoA header that sits in the core
(`Battlegrounds/AscensionBattlegroundCombat.h`). The rest of what
they need comes from core edits in `Unit.cpp`, `StatSystem.cpp`, `SpellMgr.cpp` and `SharedDefines.h`, which name
Barbarian directly, plus the shared CoA hooks and mechanics files (`AscensionClassMechanics*`, `AscensionCompat`).

### 3. Left out (not class work)

Most "other" systems are CoA server features, not classes: Mythic+ dungeons, Manastorm, the bazaar, personal bank,
mercenaries, Wildcard/Freepick rulesets, RealID friends, bug reports, tickets, Winter Veil events, and so on. The same
goes for the auth server, ban command and Refer-a-Friend changes, the DB updater changes and the 79 content-script
edits. They stay out unless you ask for one.

Some of them still need a careful look, because classes may lean on them: `AscensionCompat` (13,718 lines, the
CoA client protocol layer: 33 scripts, among them spell and aura scripts for Reaper and Venomancer), the spell
progression and talent data, and the racial abilities.

## Database

- Class data comes from the world database: `ascension_custom_class`, `ascension_custom_class_race`,
  `playercreateinfo`, `playercreateinfo_action`, `player_class_stats`, trainers, spells and talents. Some of it is in
  `modules/mod-ascension/data/sql`, and more is in CoA's 3,928 pending world updates (68 MB).
- CoA ships its own full world database (`data/sql/base/db_world`, 297 MB). FTA has its own. The port takes only the
  class tables and rows from it, not the whole database; picking those rows is part of each class's port.

## Risks found

1. **Client.** CoA is built for the Ascension CoA client. The server streams DBC rows, Lua and hot patches to it
   (`AscensionClientDbcStream`, `AscensionClientLua`, `AscensionClientHotPatch`), and some of that only works with
   that client's `Extensions.dll`. A stock 3.3.5a `Wow.exe` most likely cannot show classes above 11 whatever the MPQs contain; this needs checking
   with your client.
   Which client your players use decides how much of this layer comes along.
2. **NPCBots class IDs.** NPCBots numbers its own bot classes 12 to 20 (Blademaster, Sphynx, Archmage, Dreadlord,
   Spellbreaker, Dark Ranger, Necromancer, Sea Witch, Crypt Lord). CoA uses 12 to 20 for Barbarian through Bloodmage.
   They are creature classes and player classes, so they can live side by side, but any code that reads a class
   number without checking whether the unit is a bot or a player will mix them up. NPCBots code needs an audit for
   that in step 2. `NpcBot.Enable = 0` now turns NPCBots off completely, as a fallback.
3. **Class 10.** CoA uses 10 for its classless Hero. FTA does not use Hero: class 10 stays an empty slot, character
   creation refuses it, and the `AscensionHero*` files (22) are not ported.
4. **Spell.dbc format.** The server's `Spell.dbc` must be CoA's, with the stance columns above. The server cannot run
   CoA spell data against the stock format.

## Next: step 2 and Barbarian

1. Class identity in FTA: the enum, `MAX_CLASSES`, the DBC formats, with NPCBots and playerbots still building.
2. The shared class layer and the hooks it calls, moved into this repository as a library.
3. Barbarian end to end: its 5 files, the Barbarian lines in the engine edits, its SQL rows, then an in-game test
   with your DBCs and MPQs.

## Files here

- `core-edits.csv`: every edited upstream file with its area, size, CoA references and whether FTA edits it too.
- `hooks.txt`: every hook CoA added, and whether FTA already has it.
- `coa-library.txt`: every CoA library file with its group and size.
- `added-core-files.txt`: new files CoA added to the core outside `src/server/coa`.
