# Memory and speed audit: CoA's core against the modified FTA core

Status 2026-12-30: **plan, nothing changed yet.** Question (the owner's): did the port of playerbots' and CoA's hooks miss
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

None of these explains gigabytes. The memory is probably in data: DBCs, item templates (244,280), texts (583,570 locale rows), the
bots' item, travel and text tables, or maps. That is a guess until step 2.

## Plan

1. **Baseline** (the owner starts the servers, one at a time, 3 minutes after "ready" and again after 1 hour): build 48 with the
   bots as now; with random bots off (`MinRandomBots`/`MaxRandomBots`/`BotPool.Size` 0, on the test server); 10 Man World off;
   FTA as delivered; CoA's server with as many bots. Compare the settings that cost memory in the two `worldserver.conf`
   (grids kept loaded, preloading, threads): reading them needs the owner's permission.
2. **Where the memory goes**: log the process's memory after each loading step of the world and of the bots module (off by
   default, a few lines in the core), one build. Gives a list of loaders by size.
3. **Audit, read only**: every difference of `src/common`, `src/server/{shared,database,game}` between CoA and its base, sorted
   into: needed by bots, memory, CPU, correctness, not relevant. Then the same for the bots' module against upstream: what FTA's
   versions of the hooks do more often or keep longer. Result: a table like the one above, with a size or cost for each row.
4. **Port** in small groups, biggest measured gain first, each checked by the tests and measured against step 1. The three
   "missing" rows above are ready for this. Bots' tables that no enabled option uses are loaded on demand or not at all.
5. **Leak check**: a sample every minute for some hours with bots logging in and out (the pool does that for queues).
   Memory that keeps rising with a constant number of bots is a leak; the steps of 2 then say in which part.

Steps 1 and 2 decide the order of 4: no memory change is made on a guess.
