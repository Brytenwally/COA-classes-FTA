# Memory and speed audit: CoA's core against the modified FTA core

Status 2026-12-30: **step 3 (read-only audit) done, result below. Test branch `memory-test` and build 50 (built, release `build-20261230-50`); not measured yet.** Question (the owner's): did the port of playerbots' and CoA's hooks miss
optimizations that azerothcore-wotlk-coa has? CoA's server and FTA with NPCbots are both remembered as lighter.

## What is known

Build 48, `D:\clean FTA`, 75 bots online from a pool of 2,000 (working set of `worldserver.exe`):

| Moment | GB |
|---|---|
| 40 s after the start | 3.6 |
| 2 min, bots' travel tables being prepared | 6.2 |
| about 3.5 min, world ready, no character online yet | 7.5 |
| 6 min, bots online | 8.8 |
| 10 min, a player online too | 9.1 |

- **More than 80 % is there before anybody logs in**: look at loaded data first, not at bots online. A slow leak is neither
  shown nor excluded: that takes hours of samples.
- Speed is fine at this load: 2 ms median, 9 ms mean per world update.
- CoA's and our `Spell.dbc` have the same size (214 and 217 MB; FTA's own: 53 MB). So spells explain a difference to plain
  FTA, not one to CoA's server.
- There is no measurement of CoA's server, of FTA as delivered, or of build 46 yet. "Lighter" is a memory, to be measured.

Bases for a three-way comparison: azerothcore `14027733` (CoA) and `e7cb2f87` (FTA). First look at the differences:

| CoA's core | FTA's core | Kind |
|---|---|---|
| `Map::CreatureRelocation` finds zone, floor and water of a wandering creature only when asked (needs CoA's part in `Creature::Update`) | does it on every movement step | CPU, **missing** |
| `AppenderFile` writes the log to disk at most every 250 ms, warnings at once | after every line | disk, **missing** |
| `MapUpdater` counts finished maps with release order | acquire order | correctness, **missing** |
| `OnPlayerbotCheckUpdatesToSend` | `CanSendObjectUpdatesToPlayer` | CPU, present |
| `IsHeadlessBot` shortcuts (Player, PlayerUpdates, Group) | `IsHeadless` exists, nothing in the core asks it there | to check |
| `MOD_PLAYERBOTS` blocks (path generator, motion master, session, database pool) | none by that name | to check |

None of these explains gigabytes; the cause found by step 3 does (next section).

## Result of the audit (step 3)

### The cause: the bots' travel tables load the whole world

`TravelMgr::PrepareDestinationCache` (and the mission table after it) asks `Map::GetAreaId` for every creature spawn on
`AiPlayerbot.RandomBotMaps` (0, 1, 530, 571). In both cores that call creates the grid of the point, and creating a grid loads
its terrain, collision **and navigation mesh** (`MapGridManager::CreateGrid` -> `GridTerrainLoader::LoadTerrain`). Nothing
unloads a grid again before the server stops. So each start reads nearly every tile of four continents, bots or no bots.

| Files on disk (MB) | FTA | CoA's server |
|---|---|---|
| `mmaps` of maps 0 / 1 / 530 / 571 | 765 / 1047 / 783 / 938 = **3533** | 399 / 489 / 318 / 352 = **1558** |
| `maps` of the same | 327 | 187 |

- Fits the measurement: the module's part of the start takes 134 of 180 s (`Loaded playerbots config in 133926 ms`), and the
  process grows by about 3.9 GB in it. 1,474 grids of the four maps hold a spawn (328 / 496 / 335 / 315).
- Fits what the owner remembers: FTA with NPCbots never does this, and CoA's server does it with meshes less than half the size.
- The code is upstream's, not a hook missed in the port. **Not proven yet**: no memory log per step exists; the other tables
  of the module (items, texts) are inside the 3.9 GB too.
- 20 minutes after the start the process was at 8.2 GB (9.1 at 10 minutes): no steady growth in that time. Says nothing about hours.

### What to change, by gain

| # | Change | Gain | Risk |
|---|---|---|---|
| 1 | Area lookups at startup without the navigation mesh, and grids that hold no objects let go when the tables are done | up to about 3.5 GB and most of the 134 s; part of it comes back where bots and players walk | medium: paths into a tile not loaded yet; load it at the first path search |
| 2 | `_questTemplatesFast` is an array up to the highest quest ID, 25,012,002, for 9,516 quests; 7 IDs are above 1 million | 200 MB | low: keep the array for low IDs, the map for the rest |
| 3 | The same for creature templates (highest 11,000,014) and items (8,147,137) | about 150 MB | low, but a very frequent lookup |
| 4 | Translations: 8 languages of every text are kept (583,570 broadcast texts, about 342,700 item rows); load only chosen ones | some 100 MB (estimate) | low, needs an option |

Without code: `AiPlayerbot.RandomBotMaps = 0,1,530` leaves Northrend out (about 1 GB, estimate). It is also the cheapest proof of the cause.

### Other differences, all missing in FTA

| CoA's core | Kind |
|---|---|
| `Unit::CleanupBeforeRemoveFromMap` ends pending events before auras; else a `SpellEvent` can run on freed spell modifiers | **crash** |
| `Spell::UpdatePointers` looks up `m_weaponItem` again: a delayed spell can hit after the weapon is gone, bots change gear themselves | **crash, bots** |
| `Item::CheckSoulboundTradeExpire` accepts an item without owner | **crash, bots** |
| `CreatureGroup::MemberEvaded`, `DespawnFormation`, `RespawnFormation` work on a copy of the member list | **crash** |
| `Map::HandleDelayedVisibility` takes each unit out before running it | crash |
| `BoundingIntervalHierarchy` checks the size of its stack (upstream saw it overrun on some rays) | crash |
| `Player::ProcessSpellQueue` takes a request out before running it | correctness |
| `WorldState` and `MapUpdater`: a lock, and release order | threads |
| Database: a connection lost inside a transaction runs it again, never half of it | data safety |
| `Map::CreatureRelocation` and `Creature::Update`: zone, floor and water only when needed | CPU |
| `Creature::GetScriptId` remembers its answer | CPU |
| Headless bots skip `UpdateForQuestWorldObjects`, `GetAurasForTarget`, party packets; bots' achievements are not written to the database | CPU, bots |
| `PathGenerator` for bots: 148 points instead of 74, deep water avoided, no lava | bots' movement |
| Log file written at most every 250 ms; a missing option reported once | disk |

`NAV_GROUND_STEEP` (bots keep off steep slopes) needs meshes made with CoA's extractor: not usable with FTA's `mmaps`.

Present and fine: `CanSendObjectUpdatesToPlayer`, `RemoveAllFollowers` in `~Unit`, and the module's shared AI registries (the change
that brought upstream to 5,000 bots in under 9 GB).

How far this went: maps, grids, movement, combat, creatures, sessions, database and logging were read difference by difference.
The rest (spells, player storage, handlers, loot, scripts) was searched by keyword, so a small gain there can have been missed.
`MOD_PLAYERBOTS` blocks outside those files and how often the module calls its hooks were not compared.

## Test branch `memory-test` (2026-12-30, on the owner's order: not on `main` until tested)

Core `77d31ad`, module `95bccf6`; classes and 10 Man World as in build 48, so 48 is the one to compare with. Build 50 (49 never got a runner).

- Rows 1 to 4 of the gain table. Mesh tiles: `MapCollisionData::LoadMMapTilesForPath` (open world maps only; dungeons and
  battlegrounds share a mesh between threads and still read it whole). Tables by ID: `SparseLookup`. Languages: `LoadLocales` in
  `worldserver.conf`, empty = all. Terrain and collision of the grids asked at startup (about 0.3 GB and more) still stay.
- The rows marked crash, and the two on threads. **Not in it**: the database reconnect, the CPU rows, bots' paths, log file.
- `Server.log` has a line `>> Memory after <step>` for each loading step: this is step 2 of the plan.
- `GetItemTemplateStoreFast` is now a list of all items, not by ID. The creature template hook still gets a list by entry
  (mod-dress-npc looks up in it).
- To test: memory lines, bots and creatures walking and following over long ways and grid borders, flight, dungeons, dressed NPCs.
- When good: merge both branches into `main` / `coa` and delete them. When bad: delete them, nothing else to undo.

## Plan

1. **Baseline** (the owner starts the servers, one at a time, 3 minutes after "ready" and again after 1 hour): build 48 with the
   bots as now; with random bots off (`MinRandomBots`/`MaxRandomBots`/`BotPool.Size` 0, on the test server); 10 Man World off;
   FTA as delivered; CoA's server with as many bots. Compare the settings that cost memory in the two `worldserver.conf`
   (grids kept loaded, preloading, threads): reading them needs the owner's permission.
2. **Where the memory goes**: log the process's memory after each loading step of the world and of the bots module (off by
   default, a few lines in the core), one build. Gives a list of loaders by size.
3. **Audit, read only** (done, see above): every difference of `src/common`, `src/server/{shared,database,game}` between CoA and its base, sorted
   into: needed by bots, memory, CPU, correctness, not relevant. Then the same for the bots' module against upstream: what FTA's
   versions of the hooks do more often or keep longer. Result: a table like the one above, with a size or cost for each row.
4. **Port** in small groups, biggest measured gain first, each checked by the tests and measured against step 1. Order: the travel tables, the
   crash fixes, then CPU. Bots' tables that no enabled option uses are loaded on demand or not at all.
5. **Leak check**: a sample every minute for some hours with bots logging in and out (the pool does that for queues).
   Memory that keeps rising with a constant number of bots is a leak; the steps of 2 then say in which part.

Steps 1 and 2 decide the order of 4: no memory change is made on a guess.
