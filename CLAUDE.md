# CLAUDE.md: COA-classes-FTA (mod-coa-classes)

Ports the Conquest of Azeroth (CoA) classes into From The Ashes (FTA). Details are in `README.md`,
`docs/client-data.md`, `docs/core-map/README.md`, `docs/talent-port.md` and `tools/dbc-merge/README.md`; this
file is the toolbox for future sessions: the rules, the commands that work and what was learned along the way.

## Rules

- Always apply changes to the default branch of every repository: `main` here, in AzerothCore_FTA and in
  FTA-Build; `master` in mod-playerbots-FTA; `coa` in mod-playerbots-COAFTA. No feature branches, no pull requests.
  One exception, approved by the owner: `fta-original` in AzerothCore_FTA holds only FTA's untouched source.
- The big FTA update expected in January or February 2027: plan, state and commands are in `docs/fta-update.md`
  (paused 2026-12-26; tools in `tools/fta-update/`).
- Memory and speed against CoA's core: `docs/memory-audit.md`. Audit done 2026-12-30: the bots' travel tables load every grid
  (navigation meshes, 3.5 GB) at startup. Fix and crash fixes are on the test
  branch `memory-test` of the core and the bots' module (build 50), to be merged or dropped after the owner's test.
- azerothcore-wotlk-coa is read-only: read it as the source of the CoA classes, never push to it.
- Core changes go into AzerothCore_FTA; class code goes here.
- Never commit client files (MPQ, DBC, BLP, M2, ...), database dumps or other game data. Only code, scripts
  and ID tables (`docs/*.tsv`). Game data stays on the user's PC.
- Never write secrets into files, commits or output. Scripts read the MySQL login from the server config
  into a temporary `.cnf` that they delete; `.bat` files never store a password.
- Port only the 21 CoA classes (IDs 12 to 32). CoA's Hero class (ID 10) is not used on FTA: skip its code
  and data.
- DBC merge rule (the user's): original FTA IDs win. When a CoA row's ID is taken in FTA, the CoA row gets
  a NEW ID, and every reference to it (DBCs, SQL, C++) is rewritten to the new ID.
- Never overwrite the user's `Wow.exe`; the patched client is a separate `Wow-CoA.exe`.
- Don't delete folders on the user's PC unless we made them for a test, or the user agrees.
- In AzerothCore_FTA, stage only the paths you changed: `modules/mod-pocket-pals/**/*.tga`,
  `modules/mod-timewalking/client/*.tga` and `tools/DinkleLauncher/assets/from-the-ashes.ico` always show as
  modified (line-ending noise) and must not be committed.
- After starting a CI build, always keep checking it until it finishes, for up to 4 hours. If it fails, fix the
  errors, push the fixes and start a new build without asking first, unless the user says otherwise. Then report
  what happened: the result, the errors and the fixes.
- Keep this file up to date as a toolbox: after each successful step (a fix that works, an install, a new tool, a
  finding about the client or core) add what a future session needs, without being asked. Correct or remove what
  turned out wrong or old instead of adding beside it, say what is proven and what is only assumed, and put long
  explanations in `docs/`. This repository is public: no personal data, account names or credentials.

## Toolbox: from a report to a fix

1. **Look at the evidence.** Server: `Server.log` (refused talent uploads are logged with entry IDs). Client:
   `Logs\FrameXML.log` and `GlueXML.log` (load errors), `CoACompatErrorLog` in
   `WTF\Account\<account>\SavedVariables.lua` (Lua errors, written at logout), `Screenshots\`. Database:
   `db-query.ps1`.
2. **Prove the cause before fixing.** The cause must predict every reported symptom, the odd ones too (which races,
   which languages). The first language fix was a guess and changed nothing in game.
   - Interface problem: reproduce it in the simulator with the *installed* patch first. If it stays clean there,
     fix the simulator until it shows the same error.
   - Client behaviour the data does not explain: disassemble `Wow-CoA.exe` with Visual Studio's
     `dumpbin /disasm` (`MSYS_NO_PATHCONV=1` in Git Bash; result in `_claude_tools\work\wow.asm`) and read it.
     `python exefn.py SetSpellByID` (in `_claude_tools\work`) gives the address of a Lua function's C code.
3. **Fix, test, build into a new `_merged<n>` folder**, compare it with the previous one, then ask to install.

Commands on the PC, from the work folder (`$C` = `FTA Client/From_The_Ashes_Client`; write it out in full):

| Task | Command |
|---|---|
| Update the UI tools and the layer | `cd _claude_tools/v2 && python sync.py <commit>` (not the dbc-merge tools: `curl` those) |
| Merge DBCs | `python _claude_tools/v2/dbcmerge.py dbc "COA Server/Data/dbc" _claude_tools/work/code_ids.txt _merged<n> _claude_tools/work/summon_seeds.txt` |
| Check the merge | `python _claude_tools/v2/verifymerge.py dbc "COA Server/Data/dbc" _merged<n>` (must say `problems: 0`) |
| Make CoA spell texts readable | copy `_merged<n>/dbc` to `_merged<m>/dbc`, then `python _claude_tools/v2/spelltext.py dbc _merged<n> _merged<m>/dbc/Spell.dbc` (always from the merge's own output, before patch-J) |
| Make CoA spells safe for the client | after the texts, before patch-J: `python _claude_tools/v2/aurafix.py dbc <in>/Spell.dbc <out>/Spell.dbc` and `python _claude_tools/v2/attachfix.py dbc <in dbc> <out dbc>/SpellVisualKitModelAttach.dbc` (client only, input and output in different folders) |
| Build patch-J | `python _claude_tools/v2/buildpatch.py dbc _merged<n>/dbc _merged<n>/client/patch-J.mpq --client-patch "$C/Data/Patch-I.mpq"` |
| Talent data | `python _claude_tools/v2/talentdata.py "COA Client" _claude_tools/work/talentdata` |
| Build patch-O | in `_claude_tools/work`: `python ../v2/uipatch.py <COA Client> <FTA client> talentdata uipatch/patch-O-test.mpq uipatch/report` (full paths) |
| All 21 classes in the simulator | in `_claude_tools/work`: `python uisim_all2.py uipatch/patch-O-test.mpq` (must say `distinct errors 0`; clicks every talent) |
| One class | `simtalents.py` with `--script uisim_choose.lua` (choose a spec), `uisim_use.lua` (click everything), `uisim_tips.lua` (tooltips, reset, price), `uisim_three.lua` (micro button, level-up, choices; all classes: `uisim_allthree.py`, same use), `uisim_links.lua` (links; all classes: `python uisim_alllinks.py <mpq> 0`, then `1`, `2`, about 3 minutes each), `uisim_sig.lua` (every spec's signature talent) |
| Read an interface file | in `_claude_tools/work`: `python uisim_show.py 'fta:FrameXML\UIParent.lua' 1 80`; `uisim_grep.py`, `uisim_find.py` search |
| Query the database | `& '<work folder>\_claude_tools\installer\db-query.ps1' -Sql "..."` (read-only) |

Tests in the repository: `lua5.1 client/CoACompat/tests/test_compat.lua`, `test_client.lua`, `test_resources.lua`, `test_roles.lua`, `test_classicons.lua` (same folder),
`python tools/ui-port/test_uipatch.py`, `test_talentdata.py`, `python tools/dbc-merge/test_dbcmerge.py`, `test_spelltext.py`.

Installing client patches: ask first, check that the game is closed (`tasklist`), keep a copy of the file being
replaced in its own `_merged<n>\client`, copy, compare SHA-1. A changed client patch needs no server build, and
row order in a DBC does not matter to the server.

- Worldserver crash report (`Crashes\*_worldserver.exe_[...].txt`) to function names: take the `0001:<offset>` values of the
  first call stack, address = 0x140001000 + offset (minus 1 for every line but the first). Download that build's
  `FTA-server-windows-x64.zip` and `-pdb.zip` from the FTA-Build release, unzip both in one folder and run
  `llvm-symbolizer --obj=worldserver.exe -f -C -i < addresses`. Takes a second and nothing on the PC.
- `Server.log` and `Errors.log` are overwritten at each start: copy them before restarting after a crash.
- Worldserver frozen, not crashed ("stuck", no crash report): compare the size of `Server.log` and `MAX(logout_time)` in
  `characters` over a minute (saves run every 90 s). If both stand still and one thread uses CPU, it is an endless loop:
  `python _claude_tools\work\stacksample.py <pid> <thread id> 25` on the PC prints its call stacks as `worldserver+<rva>`;
  `llvm-symbolizer --obj=worldserver.exe --relative-address 0x<rva>` with the release's PDB names them. The last log line
  is misleading; the stack is not. `initialtick.py` / `heatsrc.py` / `mods19.py` there search Spell.dbc for the culprit.
- **An empty `SpellClassMask` on a spell modifier means every spell of the family, not none** (`SpellInfo::IsAffected`).
  Pyromancer's Burning Crescendo (-2 sec interval) had its mask emptied, as in CoA's source: Eruption (0.5 sec) ticked at
  -1.5 sec for ever and froze the world (2026-12-26). `AuraEffect::CalculatePeriodic` now refuses an interval <= 0.
- "has spell (N) that teach skill (M) which is invalid": the core deletes that spell from the character at login
  (`Player::CheckSkillLearnedBySpell`). It took four talents listed only under another class's skill line (Swarmer,
  Fearmonger, Vanguard's Shield, Beetle Poison); since 2026-12-27 class skill lines pass for CoA classes. `skillloss.py` in
  `_claude_tools\work` lists talents at risk. For 2764, 2567, 75 and languages it is only a bot's useless spell: harmless.
- "Unknown Shapeshift Type: 36, 37, 56, 57, 74" (CoA's forms): log noise, the form works.
- "Broken spell #N learning not allowed": the spell crafts an item missing from `item_template`. Each try also deletes the
  spell from every character in the database, so check `CanLearn` (CoAClassService) before teaching. The class crafts
  (Ranger, Necromancer, Witch Doctor, Stormbringer) are not ported as items, the user's choice: `freecrafts.py` makes each
  spell do what its item did, free. **Run it on the server's and the client's Spell.dbc after every merge.**
- FTA names are one word, 12 letters (CoA: two words, 25). SquidBots' `AiPlayerbot.CoaBotSurname` must be 0 in builds
  before mod-playerbots-COAFTA e36e01e (later ones force it): "Velanrous Bot" gave SQL error 1406, a character missing from
  the database, and a crash in `LogoutPlayer` at its login (guarded since AzerothCore_FTA d20953e).

- Level-up learning: `CoAClasses.AutoProgression` (0 off, 1 CoA classes, 2 stock classes too). `SynchronizeProgression` runs at
  level up and login: built-in lists first, then `LearnFromClassTrainer`, everything the class trainer would sell.
- Syntax-check a changed server file here before a build of up to 3 h 30: `clang++ -std=c++20 -fsyntax-only -w` with `-I` for every
  folder under the core's `src/common`, `src/server/{game,database,shared}`, `deps/fmt/include` and the module's `src`. ~1 min.

- Client crash 0x728179 reading 0x24 (solved, confirmed in game 2026-12-26): the Cultist's Rift (806250) has aura type 354,
  and the 3.3.5a client only knows 0-316. It crashed on cast, and at login while the aura was on. `aurafix.py` turns such types
  into dummies (4) in the client's Spell.dbc only: **the server must keep the real types, so never copy a client `dbc`
  folder that went through it to the server**. Its visuals and empty SpellVisualKitModelAttach rows (`attachfix.py`, kept as
  a harmless clean-up) were not the cause. Installed: patch-J of `_merged16` (`_merged15` was only a test).
- Client crash 0x7FE1B7 reading 0x40 (solved, confirmed in game 2027-01-02; Mana-Tombs): the Necromancer's Corpse Explosion plays visual kit
  220 on the corpse; the client fails in the kit's procedure 13. Seen on ethereals. `kitfix.py <patch-J> <new patch-J>` takes
  the procedure out of that kit (client only; run it on every new patch-J). `0x1F3` and a kit ID on the stack = a visual the
  server played directly (`SendPlaySpellVisual`): grep the modules for the ID.
- Reading a crash `.dmp` without disassembly: walk the MINIDUMP memory list for spell IDs and visual/icon IDs on the crashing
  thread's stack; a copied Spell.dbc row there names the spell the client was handling.

- "Your build is not valid. Check [talent]" and `requires entry X in the uploaded build` in `Server.log` (2026-12-26): the server's
  class tables were built empty. They are built once, on first use, and SquidBots creates its first characters while the world
  still loads, before `OnStartup` read the talent data. Sign: every `Initialized Character Advancement` line says 0 known
  entries. A restart without new bots cures it; since then the data loads in `OnLoadCustomDatabaseTable`. **Load data that a
  player's creation can need there, not in `OnStartup`.**
  It also made low-level bots refuse invitations: a bot below 15 invited by a player of 15 or more is rebuilt at the player's
  level (`AiPlayerbot.CoaLive.InviteFinderLevel`), and that failed without talent data. Since then no reason makes a bot refuse.

- After building patch-O, compare its file list with the installed patch (`python cmpmpq.py` in `_claude_tools\work`): a stub in
  `client/CoACompat` that names a CoA global (`C_Spell = ...` or `"C_Spell"`) makes `uipatch.py` leave CoA's own file out, and
  the simulator does not notice. Write `_G.C_Spell` to add to a table CoA's file still provides.

- Dungeon Finder roles: melee, ranged, caster and support specs are damage; Fleshweaver (25) and Grovekeeper (58) may queue as
  healer too. Two copies of the table: `src/shared/AscensionDungeonRoles.h` (server, via `OnPlayerSelectLfgRoles`; bots too) and
  `client/CoACompat/CoACompat_Roles.lua` (`GetAvailableRoles`; the 3.3.5 client only knows stock classes). Change both. Spec
  roles: `CoATalentData.lua`'s MeleeDPS/RangedDPS/CasterDPS/Tank/Healer/Support flags; its `Role` number is unreliable.
- The 3.3.5 client's own `SetLFGRoles` drops the roles it thinks a class can't play; for a CoA class that is arbitrary (seen
  in game: Felsworn only tank, Sun Cleric only damage). `CoACompat_Roles.lua` keeps the choice itself, gives the client any role
  it accepts, and sends the real one as `COA1 l`; the server's `Allowed()` turns a wrong role into the specialization's.
  Bloodmage gets no role at all from the client, which then refuses to queue ("You must select at least one role"): `JoinLFG`
  and `CompleteLFGRoleCheck` go to the server as `COA1 j` and `COA1 c` instead, which queues the client's own packets.

### CoA spells and the engine (audit of 2026-12-26)

- Report: Stormbringer's Shock and Charge gave no Static. Cause: they grant it with **spell effect 175**, one of CoA's own
  effects (165-198). FTA knew their numbers but the handler table held `EffectNULL`, so they did nothing, without any
  error. About 2,000 class spells use one. Volt and Electrocute use a class script and worked.
- The gap was wider: thousands of CoA engine lines (Unit, Spell, SpellInfo, auras, stats) had not been moved. Ported since:
  all effects CoA handles, CoA's aura types, 64-bit form masks (Spell.dbc columns 13 and 15), cost, range, cast-while-moving, crit,
  avoidance, modifier and pet rules, `SpellInfoCorrections`. **When a class spell silently does less than its tooltip,
  look first at its effect and aura numbers and whether the core handles them.**
- Spells also point at other spells through `MiscValue` (effects 165, 171, 173, 176, 177, 192, 195). The DBC merge did not
  translate those for moved IDs; `FixMovedAscensionSpellReferences` in `SpellInfoCorrections.cpp` does it at start.
- Tools: `tools/core-audit/` (`miss.py` lists, `show.py` prints, `pick.py` applies, `ctx.py` finds misplaced merges, then
  compile). `ctx.py` is not optional: patch once put a rule between an `if` and its block, and it compiled.
- A second pass over changes that name a CoA class or a power found more: Rangers never regenerated Focus, periodic gains of a
  second power (Primalist Rage) were refused, the Shadowhound and Tinker pets never got their scripts, Tinker heals did not
  work on machines, casting dismounted the Mechsuit. Filter `miss.hunks()` by keyword to repeat it.
- `pick.py` translates every number found in the moved-ID table, creature entries too (500481 is a creature): read its `id` lines.
- `ChrClasses.dbc` is not the whole truth for powers: `GetDefaultPowerForClass` in `Player.cpp` gives Starcallers mana.
- Effect 184 (random trigger, 6 class spells) has no handler in CoA either.
- Left out on purpose: combat log, Reborn/Twin, battleground tuning. Level scaling will be its own mod much later, not part of
  this one (owner's decision, 2026-12-26).
- Class balance: spells 887000-887090 (damage to monsters, damage taken, healing) and +100 (players), one per class and one per
  specialization, kept on by `AscensionClassTuning::Synchronize` (`CoAClasses.ClassBalance`, default 1). The engine reads auras
  341 and 322 of exactly these spells in `Unit::GetAscensionNormalTuningDamageMultiplier` and its PvP twin.
- Buff stacking: groups 2000180-2000184 count only the strongest raid aura, also across aura types (`GetTotalAuraModifier` with
  two types). Stack rule 5 refuses a weaker class buff. The data is `sql/coa_world_rules.sql`; it must run AFTER
  `coa_world_import.sql`, which restores older rules, and together with a worldserver that knows rule 5.
- A creature whose display has no `creature_model_info` row never spawns (`has no model N defined in table
  creature_template_model` in Errors.log; the summon fails silently and its resource stays). `worldimport.py` does not
  copy that table: the sizes of all class displays are at the end of `sql/coa_world_rules.sql`. A new class creature or
  display needs a row there. Errors.log lists gaps at start-up as `No model data exist for CreatureDisplayID`.
  The table is only read at start-up, and a row for a display missing in the DBC crashed worldservers up to build 51.
- Stock items with class mask 32767 or 262143 mean "everyone" (about 7,000 items): bits 12-15/12-18 were unused when Blizzard
  wrote them and do not name CoA classes. The core strips them (`StripUnusedClassBits`, SharedDefines.h); upstream has the same
  fault. Stock spell books are not opened to CoA classes. The client keeps old answers: delete `Cache\WDB` after such a change.
- Not planned (owner, 2026-12-26): about 39 CoA ranged spells have cast times 0.5 s too long (CoA's client drops the stock +500 ms, ours does not);
  fix with cast-time rows in the DBC patch, client and server together. Two-handers by right click into the off hand
  (Felsworn, Sun Cleric) go to the main hand; dragging works.

## Repositories

| Repository | Role | Branch |
|---|---|---|
| [AzerothCore_FTA](https://github.com/Brytenwally/AzerothCore_FTA) | FTA core: AzerothCore + NPCbots + Eluna + AIO + custom modules | main |
| [mod-playerbots-FTA](https://github.com/Brytenwally/mod-playerbots-FTA) | the first playerbots port (stock classes); no longer in the builds | master |
| [COA-classes-FTA](https://github.com/Brytenwally/COA-classes-FTA) | this module (`modules/mod-coa-classes`) | main |
| [FTA-Build](https://github.com/Brytenwally/FTA-Build) | CI: builds the core and its modules for Windows, releases | main |
| [mod-10-man-world](https://github.com/Brytenwally/mod-10-man-world) | raids of 10 in dungeons and battlegrounds; runs on the CoA core and on FTA | master |
| [mod-dungeon-clear](https://github.com/Brytenwally/mod-dungeon-clear) | Dungeon Clear: tank bots lead a dungeon; upstream's copy, unchanged | coa |
| [mod-bonusloot](https://github.com/Brytenwally/mod-bonusloot) | Our own module: dungeon and raid bosses drop extra items (written 2027-01-02, not built for Windows or tried in game yet) | main |
| [azerothcore-wotlk-coa](https://github.com/Brytenwally/azerothcore-wotlk-coa) | CoA source, READ-ONLY; class code in `src/server/coa/` | - |
| [mod-playerbots-COAFTA](https://github.com/Brytenwally/mod-playerbots-COAFTA) | "SquidBots": playerbots for the CoA classes, adapted to FTA (`modules/mod-playerbots`); its CLAUDE.md lists what differs | coa |

FTA-Build and COA-classes-FTA are public. In a cloud session the module is checked out next to the core and
symlinked as `<core>/modules/mod-coa-classes`; compile single objects with ninja to check changes.

## Merging upstream

Last merged: `Conquest-of-AzerothCore/azerothcore-wotlk-coa` at 48e4e471 (2026-12-27), 2026-12-28; before that 3cfe3673.
Our copy of that repository is read-only: fetch upstream's `main` into it as `up/main`, never push.

1. `python3 tools/upstream-merge/merge.py <checkout> <last merged> up/main apply`: a three-way merge with the spell numbers
   translated. **Without the translation it is wrong without a conflict**: 2,659 CoA spells have another number here.
   Then grep the added lines for numbers of `docs/spell-id-remap.tsv` with any suffix (`500154u` was missed once).
2. What the new code includes and FTA lacks gets a small stand-in in `src/shared/` (`AscensionPvEInstance.h`,
   `AscensionBattlegroundCombat.h`). Left out: PvE/PvP item power, health shown at the player's level, Lua sent to the
   client by the server (Runemaster's Ancient Teachings tooltips), scripted private instances.
3. `git diff <old> up/main -- src/server/game` holds the class parts of the core (Unit, SpellInfo, Spell, Player,
   SpellAuraEffects): port them to AzerothCore_FTA by hand, numbers translated. About two thirds of upstream is dungeons,
   quests and world content FTA doesn't have. A class fix often moves work between script and core: port both or neither.
4. Class rows of `data/sql/updates/pending_db_world` go to the end of `sql/coa_world_rules.sql`, numbers translated,
   without the `coa_client_*` tables (those are texts and spellbook rows for CoA's client; here they would be a DBC patch).
   Not taken in December: the spellbook tab of Timeblender (572378), Skulltaker's missing next rank (800168, 803899,
   803900), new texts of Godslayer, Spirit Bombardment and Serpent Wards.
5. Check that every newly used spell exists in the merged `Spell.dbc`, compile what changed and what includes a changed
   header, run `wincheck.py`.

The bots merge separately: see "Merging upstream" in mod-playerbots-COAFTA's CLAUDE.md.

## Class IDs

The core enum keeps CoA's internal names; the titles players see differ:

| ID | Enum | Title | ID | Enum | Title |
|---|---|---|---|---|---|
| 12 | BARBARIAN | Barbarian | 23 | NECROMANCER | Necromancer |
| 13 | WITCH_DOCTOR | Witch Doctor | 24 | PYROMANCER | Pyromancer |
| 14 | DEMON_HUNTER | Felsworn | 25 | CULTIST | Cultist |
| 15 | WITCH_HUNTER | Witch Hunter | 26 | STARCALLER | Starcaller |
| 16 | STORMBRINGER | Stormbringer | 27 | SUN_CLERIC | Sun Cleric |
| 17 | FLESHWARDEN | Knight of Xoroth | 28 | TINKER | Tinker |
| 18 | GUARDIAN | Guardian | 29 | PROPHET | Venomancer |
| 19 | MONK | Templar | 30 | REAPER | Reaper |
| 20 | SON_OF_ARUGAL | Bloodmage | 31 | WILDWALKER | Primalist |
| 21 | RANGER | Ranger | 32 | SPIRIT_MAGE | Runemaster |
| 22 | CHRONOMANCER | Chronomancer | | | |

Class folders in `src/classes/` use the titles.

## What the core already has (AzerothCore_FTA)

- Playerbots hooks and accessors; `NpcBot.Enable = 0` turns NPCbots off completely.
- The CoA class IDs, per-class formulas routed through a legacy-class fallback, the shared class layer
  (class hooks), the core APIs the CoA class code calls.
- `ObjectMgr::GetTrainerFor` (CoA classes can train at any class trainer); creature family read as uint16.
- `PlayerScript::OnPlayerSelectLfgRoles(Player*, uint8& roles)` (`PLAYERHOOK_ON_SELECT_LFG_ROLES`): the Dungeon Finder roles
  a player queues or answers a role check with.
- `PlayerScript::OnPlayerCreateInitialItems(Player*, bool& handled)` (`PLAYERHOOK_ON_CREATE_INITIAL_ITEMS`):
  a module that sets `handled` replaces CharStartOutfit and `playercreateinfo_item`; returning false
  aborts character creation.

- Accessors for SquidBots: `WorldSession::IsBot`, `ObjectMgr::GetTrainers`, `Unit::SendPlaySpellVisual(guid, id)`,
  `Player::BotCanUseItem`, `Item::CreateItem(..., temp)` (no item GUID used up).

## This module

- `src/CoAClassCoreScripts.cpp`: connects the core's class hooks to CoA's class dispatcher and resource
  service. `src/engine/`: Defiance, resources, CoA's talent data/state and `CoAClassService.cpp` (CoA's
  `AscensionClassService`: class spells by level, talents, specs, stored builds; see `docs/talent-port.md`).
- `src/CoAClassBaseline.cpp`: on create, login and level-up gives the CoA classes their racial spells,
  class spells, languages, weapon/armor proficiencies and skills (from `src/shared/AscensionStarterData.h`,
  generated from CoA with the merge's spell remaps), and the starter kit (all-or-nothing; if an item
  template is missing it logs and the core's stock outfit is used). Player settings `coa.class_baseline` and
  `coa.class_starter` (revision 1) mark what was done.
  Languages need both the skill and its spell (Common 668, Orcish 669, ...: the core's `lang_description`).
  The core teaches the spell with the skill only where SkillLineAbility allows the race and class, and FTA's
  rows there only cover classes 1-11, so `GrantLanguageSpells` teaches the spell of every language skill at
  creation and on each login. CoA gives every CoA class both Common and Orcish whatever the faction.
- `conf/mod_coa_classes.conf.dist`: `CoAClasses.Enable = 0` turns every class script off.

## Client and data pipeline (`tools/dbc-merge/`, runs on the user's PC with Python)

Order: `dbcmerge.py` -> `verifymerge.py` -> `buildpatch.py` (patch-J, DBCs) -> `artpatch.py` (patch-K: icons,
spell effects, sounds, pet/form/summon models only, no other creature models) -> `gluepatch.py` (patch-L,
character creation screen) -> `itempatch.py` (patch-N, starter gear looks, plus the server Item tables) ->
`freecrafts.py` (server and client Spell.dbc) -> `worldimport.py` (world SQL) -> `worldapply.py` (backs up, then applies in one transaction).
`exepatch.py` makes `Wow-CoA.exe`.

Learned the hard way:

- The client reads SkillRaceClassInfo and SkillLineAbility through one pointer and one count per skill (Wow.exe
  0x812200), so **the rows of a skill must follow each other in the file**; of split rows only the last run
  counts. `dbcmerge.py` groups them (`GROUPED_BY_SKILL`): never sort these two by ID. Confirmed in game on 2026-12-22. A language is listed
  (0x6E0640 -> 0x812410) when its spell is known and both tables have a row allowing the race and the class.
- SkillLine rows with the same name in FTA and CoA (weapon skills, armor, languages, professions) are the
  same skill: the merge keeps FTA's ID ("same" in `dbcmerge.status`). Remapping them broke every
  SkillRaceClassInfo link and the classes lost their proficiencies. Only CoA's own class lines move
  (26 -> 11816, 50 -> 11817, 51 -> 11818, 78 -> 11819, 142 -> 11820, 373 -> 11821).
- Spell IDs that clash get new IDs (about 691500 and up); `docs/spell-id-remap.tsv` lists them and the C++
  uses the new IDs.
- The FTA client already has a `Patch-M.mpq`: ours are patch-J, K, L and N. FTA's own patches: Patch-5, I, M,
  R, S-002, YB, YD, YE, ZA, patch-X, Z, ZB, ZC.
- Item looks (ItemDisplayInfo): 84 of CoA's 105 starter-gear looks clash with different FTA looks; those get
  new IDs from 900000 (free on both sides), written to Item.dbc and `item_template.displayid`. The remap TSV
  needs 3 columns (id, new id, icon) for `read_remap`.
- The stock 3.3.5 `Wow.exe` crashes or says "Too many classes" on the character creation screen with more
  than 10 classes; `exepatch.py` (input SHA-1 `6c4ddbcb61d044882340e36234d1f040756be8f1`) enlarges the random
  class buffer. The patched exe's SHA-1 is `75af2d643313d51bbafb3546c09ddec4825622a4`.
- Delete the client `Cache` folder after changing DBCs or items.
- Character creation: every race (FTA's own races 9, 14, 17, 22-26 included) offers only the 21 CoA
  classes. Server: `CoAClasses.DisableStockClasses` (default 1) adds classes 1-11 to
  `CharacterCreating.Disabled.ClassMask` (bots, GMs, existing characters unaffected). Client: dbcmerge
  drops the stock CharBaseInfo pairs and gluepatch hides their buttons (`--keep-stock-classes` on both
  keeps them). FTA's new races "support" a parent race (High Elf -> Human racials, Broken -> Draenei, ...);
  dbcmerge adds SkillRaceClassInfo/SkillLineAbility rows and worldimport copies FTA's race-wide
  playercreateinfo_skills/spell_custom rows (classMask 1535) with the CoA class mask so those races keep
  their racials, languages and riding. `artpatch.class_spells` ignores those rows.
- worldimport takes `code_ids_mapped.txt` (remapped IDs); with `code_ids.txt` some pet spells drop out.
- The creation screen's outfit preview is client-only: CharStartOutfit.dbc (packed record `<I4B72I`: ID;
  race, class, gender, outfit; ItemID[24], DisplayItemID[24], InventoryType[24]; header field count does not
  match the record size, so dbclib reads it raw). CoA's rows of its classes are all empty (CoA's client draws
  the preview another way) and FTA's new races had none, so the preview was unclothed. `itempatch.py` writes
  CharStartOutfit.dbc into patch-N (loads after patch-J) with each class's equipped starter gear
  (`LiveStarterItems` slot < 19) for every CharBaseInfo pair, both genders; the server's copy is unchanged.
- Tools that read the FTA client must skip our own patches (`OUR_PATCHES` = patch-J/K/L/N in gluepatch and
  itempatch); once installed, they would otherwise be read back as FTA's data.
- Run the tools with plain `python`, not `python -I`: `-I` drops the script folder from the path and the
  imports between tools (`from artpatch import ...`) fail.
- Known gap: `Item\ObjectComponents\Weapon\1htrollspear01.blp` (Headhunter Spear) is in neither client.

## Raid frames (`tools/raid-frames/`)

- FTA's client has no retail-style raid frames. DragonUI's "Compact Frames" module (Modules > Advanced > Other) only
  restyles them: without an addon that creates `CompactRaidFrameContainer` it does nothing. CoA's own addon is
  `Ascension_CompactRaidFrames`.
- `adapt.py <source> <new folder>` turns the public addon CompactRaidFrame 1.2.2 into the CoA version. The addon has no
  licence: never commit it, only the script.
- Why it needs adapting: unmodified it replaces `Mixin`, `C_Timer`, `CreateColor`, `IsInRaid`, `Texture:SetAtlas`, ...
  of patch-O (talent window), and errors on every aura for classes without a list of castable buffs. The adapted one keeps
  its helpers in `CompactRaidFrameEnv` (`Env.lua`: what is exported); class rules are in `CoA.lua` (own buffs, own role).
- Combat: the client blocks Show/Hide/SetPoint/SetAttribute on secure frames (ADDON_ACTION_BLOCKED). Group members get
  `RegisterUnitWatch`; the addon's own Show/Hide runs out of combat only. The test's BLOCKED lines must be empty.
- CoA globals left by patch-O make addons take FTA for CoA's client (DragonUI called `UnitPvEPower`, which needs
  `GetInventoryItemTrueID`): remove such functions in `RESTORE_LUA` (uipatch.py) when the talent window doesn't need them.
- Not covered: incoming heals and absorbs of CoA spells, roles of other players without a Dungeon Finder role.
- Test: `simraidframes.py` (per class about 10 s, several at once); it runs with public stock interface files.

## Other addons and CoA classes (`tools/addon-fixes/`)

- To find what breaks: the client's `WTF/.../SavedVariables/BugVault.lua` keeps all Lua errors with counts. Group by the
  first error of a login; most of the rest follows from it. It holds character names: never commit it.
- Typical cause: a table by class token with the stock classes only, read at load. Our own interface (patch-O) gets fixed
  in `CoACompat_*.lua`; FTA's addons with `fix_addons.py <AddOns folder> <output folder>` (writes copies, stops when the
  text has changed). For addons: `CoACompat.RolesOfSpec(spec)` (tank, healer, damage), `CoACompat.StyleOfSpec(spec)`
  (MELEE/RANGED/CASTER), `CoACompat.ClassIcon(token)`, `C_CharacterAdvancement.GetActiveChrSpec()`.
- DBM-Core stopped loading at all (no role entry for the class). FTA's DBM is Zidras/DBM-Warmane, commit 4a53b451, so it
  can be tested with `uisim.py` here (load DBM-StatusBarTimers first; replace `EnumerateFrames`, it is slow there).
- `CoACompat_RaidPanel.lua`: the class buttons of Blizzard's raid window have places for ten classes only.
- In combat never call `ActionButton_Update` (it shows the button: blocked); the State/Usable/Cooldown/Count parts are fine.

## Repack installer (`tools/installer/`)

- `make-package.bat` (maintainer) makes the package: server build from the latest FTA-Build release, a zip or a folder
  (or `later`: all but the two .exe files, which are copied into `server\` by hand; not zipped then), server DBCs +
  Item tables, world SQL, patch-J/K/L/N/O, and from GitHub the playerbots SQL (`sql\playerbots`) and FTA-Build's two
  database scripts. Answers can come from `COA_BUILD`, `COA_DBC`, `COA_ITEMS`, `COA_WORLD_SQL`, `COA_PATCHES`,
  `COA_OUT`, `COA_VERSION`. It refuses the client's Spell.dbc (after `aurafix.py`) as server DBC.
  Current inputs: the last package's `dbc` folder (all 72 files; `_merged18\dbc` has only Spell.dbc), `_merged5\items_dbc`, `_merged5\world\coa_world_import.sql`, the FTA client's `Data`.
- `install.bat` (end user, batch + PowerShell in one file): asks for server and client folders, backs up to
  `<server>\CoA-classes-backup\<stamp>\` with `manifest.json`, dumps the world tables the SQL touches, applies the
  world SQL, then runs `apply-playerbots-sql.bat` with the server's own settings (`FTA_DB_*`, `FTA_SQL_DIR`). If the
  MySQL user may not create `acore_playerbots` it walks the user through `fix-playerbots-db-access.bat`. It never
  replaces a `.conf`: missing options are appended between `# BEGIN/END CoA classes installer <stamp>` lines, then
  the options in `$ConfValues` are set in place (NPCbots off, playerbots' SQL updater off, max level 70, quests in raids, the bot pool
  of 2000 with 75 online, the level 70 brackets; same values as the user's own server: keep both alike); a new
  `playerbots.conf` gets the server's MySQL login. Makes `Wow-CoA.exe` from the user's own `Wow.exe`, moves the
  Cache into the backup. Revert undoes all of it: it lists every
  backup of the server folder (old installers' too), undoes all installs back to the chosen one, newest first, refuses
  points whose backup files are missing, follows a renamed server or moved client folder, and offers account copies that are
  newer than the last install still there. Accounts, characters and the playerbots database are dumped before
  the install (manifest entry `players`); Revert asks whether to put the three back (always together: the bots' records
  name accounts and characters by number) and first copies today's state to `before-revert-<time>`. Installs before
  2026-12-27 have no such entry. Comparing a reverted server with a fresh one (2026-12-27): files the same; in the world
  database only FTA's own first start (random herb/ore spawns, update lists, version) differs.
- The package also carries the SquidBots addon (`client\Interface\AddOns\SquidBotsLite`, GPL, taken from the client;
  not in this repository); `install.bat` keeps a newer one. `clean-client.bat` takes everything the installer added out
  of a client only (for people with one client and two servers); it compares patches with `package.json` and asks about others.
- Also in the package: the adapted CompactRaidFrame (from the client, version must end in `-CoA<n>`; its source has no
  licence, so never commit it) and `client-fixes\` = the output of `tools/addon-fixes/fix_addons.py`, run on the ORIGINAL
  addons (`COA_FIXES`). Its `replaces.json` holds the originals' SHA-1: `install.bat` replaces only those, and leaves
  another version alone. Originals of 2027-01-02: `_merged24\backup_install` in the work folder.
- [mod-10-man-world](https://github.com/Brytenwally/mod-10-man-world) is in the builds from 48 on (47 failed), idle until
  `configs\modules\mod-10-man-world.conf(.dist)` exists. The build's package has the `.conf.dist`; `install.bat` copies
  it only when the user answers y to "Turn on 10 Man World? (y/N)" or the server has it already (it makes every
  open-world mob 4x as tough, for solo players too). When copying a build by hand, leave that file out. It needs no DBC change; see "DBCs" in its README. FTA-Build input: `tmw_ref`.
- [mod-dungeon-clear](https://github.com/Brytenwally/mod-dungeon-clear) (3.7.1, prepared 2027-01-02, not built or tried in game yet)
  stays unchanged. What it needs from FTA: the hook `OnPlayerEnvironmentalDamage` and `Map::IsScriptedPrivateInstance` (core), two
  small headers in `src/Ai/Coa/Compat` of SquidBots, and FTA-Build's `scripts/prepare-dungeon-clear.py`. None of its spell IDs are
  in the remap. `.dc on/off/pause/skip/status/bosses`; settings in `configs\modules\mod_dungeon_clear.conf` (made by `install.bat`
  like every module's). It covers all TBC dungeons, and of the TBC raids Karazhan and Gruul. Differs from FTA: FTA's own dungeons
  have no events there. FTA's Sethekk Halls freezes creatures until a player sees them (harmless). To check a new version,
  compile its files against the core (`-fsyntax-only`, 231 files, about 3 minutes with a precompiled header; one that has Playerbots.h breaks
  `Lab/DcLabOracles.cpp` and the core's `Player.cpp`, which compile without it).
- FTA-Build builds on every push to its `main`: put `[skip ci]` in the commit message and dispatch the build by hand.
- Testing it: PowerShell 7 and MySQL 8 (`secure-file-priv=NULL`) or MariaDB in the container with a fake repack (install, install again, revert both: all
  files, tables and `updates` rows as before).
- Releases exist since `build-20261221-22`; `make-package.bat` downloads the latest.
- Good builds: 46 (2026-12-27, core 59659e7, bots 2718b9c, this module 9bee0e3; talents survive a relog, ground markers,
  Well of Eternity tactics) and 48 (2026-12-28, core e68342a, bots 7030ae0, this module 35138d8, 10 Man World 79ca90f; upstream's
  fixes up to 2026-12-27, SquidBots 3.7.0).
  Build 53 (2027-01-01, core a88e456, bots 1b9d738, this module 3488314, 10 Man World 79ca90f) is the last good one: the next
  `wincheck.py` starts from its commits.
  MSVC needs `target_link_libraries(modules PRIVATE mysql)` in SquidBots' cmake, or `mysql.h` is not found.

Updating the shareable package after a build (`<work folder>\Installer\FTA-CoA-Classes-<date>`): replace the changed client
patch, `server\worldserver.exe`, `server\authserver.exe`, the two `.conf.dist` files and the SQL, then the checksums in
`package.json` (the exes are not listed there on purpose). Simplest: copy the last package folder to a new date and run
`pkg48.py` in `_claude_tools\work` on the copy (change its build, commits and folder names; without `--write` it only lists).
Then rehearse the update in the container rig: install the last package, the new one over it, revert, and compare. An update
over an older install keeps the user's settings and only appends the options `playerbots.conf` lacks (83 for build 48).
Current package: `FTA-CoA-Classes-20270102-build53-2` (folder and .zip, build 53; `-2` has the raid frames, addon fixes, a newer patch-O and the patch-J of `_merged25`), made in one go with `make-package.bat`: answers
in the environment, `COA_BUILD` = the unzipped release, run with `Invoke-Expression ([IO.File]::ReadAllText(<make-package.bat>))`
(no pause at the end), about 4 minutes. Then `diff -rq` it with the package before: only the intended files may differ. Rehearsed
in the container (install, revert: databases, server and client as before) with the real world tables of `coa_world_rules.sql`.
The world table backup does not look at `UPDATE` lines: a table that the rules only update must also be in the import (`creature_template` is).

## CI (FTA-Build)

```bash
gh api -X POST repos/Brytenwally/FTA-Build/actions/workflows/build.yml/dispatches -f ref=main -f 'inputs[windows]=true'
```

Add `-f 'inputs[release]=true'` to publish a release. Inputs `core_ref`, `module_ref`, `coa_ref` pick
branches (defaults main / master / main). A new run cancels older ones, and so does a push to FTA-Build.
Builds are Windows only for now (the user's choice): MSVC 2022, errors listed in the run summary and in the
`build-log-windows` artifact, then the release. Linux is off; `-f 'inputs[linux]=true'` still builds it.
Windows artifact: `FTA-server-windows-x64.zip` (install tree at the root, `configs\*.conf.dist`,
`configs\modules\*.conf.dist`, `source\` SQL, helper `.bat` files) and a separate `-pdb` zip.
- `rc.exe` gets every module's include folders on its command line and fails above 32,000 characters, at the very end of
  the build (MSB6003, build 47). FTA-Build's `scripts/windows-rc.ps1` shortens the list and compiles the resource first.

## The user's PC (Windows)

Work folder subfolders:

- `From_The_Ashes_Repack_V1_1`: the FTA server. `configs\worldserver.conf` (`DataDir = "./Data"`, DBCs in
  `Data\dbc`), `configs\modules\`, bundled MySQL in `mysql\bin` (port 3306, started with `MySQL.bat`), helper
  `apply-playerbots-sql.bat` and `fix-playerbots-db-access.bat`. MySQL may not be running: start
  `mysql\bin\mysqld.exe --defaults-file=<repack>\mysql\my.ini` minimized with `Start-Process` (reading
  `MySQL.bat` was refused as credential exposure). The `acore` DB user has rights only on
  acore_auth, acore_characters, acore_world and acore_playerbots (it cannot create databases).
- `FTA Client\From_The_Ashes_Client`: the client (`Wow.exe`, our `Wow-CoA.exe`, `Data\`).
- `COA Server` (CoA server data, `Database\Clean\databases.sql.gz` world snapshot), `COA Client`.
  The CoA repack's MySQL login is in `COA Server\mysql\admin-client.ini`: use it, never print it.
- `dbc\`: untouched FTA server DBCs.
- `_claude_tools\v2\`: the PC copies of the tools (keep them hash-identical to the repo);
  `_claude_tools\installer\`: installer copies and `db-query.ps1 -Sql "..."` (read-only queries as the world
  DB user; it selects no database, so name it: `acore_world.table`, `acore_characters.table`).
  `_claude_tools\work\`: scratch scripts and logs.
- Where the installed files come from (compared by checksum, 2026-12-28): server `Spell.dbc` `_merged18\dbc`; client patch-J
  `_merged18\client`, K `_merged\client`, L and N `_merged5\client`, O `_merged21\client`. The world SQL that was imported and
  its backup are in `_merged5\world\`. The other `_merged*` folders are history. Server releases: `_claude_tools\release-<build>\`.
- `D:\clean FTA`: the second server, for testing the installer; both servers have build 46.
- `_claude_tools\release-20261223\`: the unpacked server release with SquidBots; `staged\` holds its configs, ready to copy
  (the server's own playerbots database line, 50 bots, SQL updates left to the `.bat`).

Working on the PC: Windows PowerShell 5.1 (no `&&`) and Git Bash. PowerShell commands that contain `(` or
non-ASCII text may be refused by the remote checker: put them in a `.ps1` file and run it with `&`
(`powershell -File` is blocked by the execution policy). The system language is Italian.

Permissions: work on the PC runs under the user's auto mode. Writing to the live world DB, replacing server
or client files and replacing `worldserver.exe` are refused unless the user has just asked for that exact
action in their own words; ask with the action and its target named, then run exactly that. Never retry a
refused action in smaller pieces or with another tool. Downloading a file to the PC: `curl` from
raw.githubusercontent.com (then compare SHA-1 with the repo).

## Status

Done: core hooks, all 21 classes ported and compiling, DBC merge, client patches J/K/L/N, `Wow-CoA.exe`,
world import, proficiencies/languages/starter gear, the repack installer. Characters of the new classes can
be created and their spells work.

Talents and specs: the server side is ported (`src/engine/CoAClassService.cpp`, talks to the client over
addon whispers with the prefix `COA1`, see `docs/talent-port.md`); `tools/ui-port/talentdata.py` writes the client's talent data (Lua tables)
from the merged DBCs; `client/CoACompat/` is the window's compatibility layer (CoA's client built-ins in
Lua); `tools/ui-port/uipatch.py` packs CoA's window, the layer and the data into `patch-O.mpq` (built on the
PC from the CoA client). In game (2026-12-22) a spec can be chosen and both trees show. Fixed after that test and installed
the same day (`_merged8\client\patch-O.mpq`), since confirmed in game: empty tooltips of unlearned talents, resetting the trees, the unlearn price. CoA's interface strings are in its `GlobalStrings.dbc`
(loaded by its DLL), not in Lua.

Before installing patch-O, run `tools/ui-sim/simtalents.py` (the interface in a simulator; see the doc).

Talent facts worth knowing (more in `docs/talent-port.md`):

- A specialization is granted only together with its signature talent, a paid class talent (first example spell in
  ChrSpecs.dbc). An upload needs both; the server derives the other free entries itself.
- Stock `RestrictedExecution.lua` freezes the string methods. Anything that adds to `string` must load before it,
  first in `FrameXML.toc`.
- The client's `GameTooltip:SetSpellByID` only shows spells the player knows; `SetHyperlink("spell:<id>")` shows any.
  The layer sends unknown spells through the link. All 3616 talents have descriptions: none are placeholders.
- Links (the arrows): `ConnectedNodes` lists the entries *above* an entry. One learned is enough, since many entries
  link to both halves of a choice; CoA calls a refusal "Missing node connection". Only the window checks this: neither
  CoA's server source nor ours does. That any rank of the upper talent is enough is an assumption.
- Entries sharing a `Group` are the two halves of a choice (289 pairs, same cost and links). Learning one replaces the
  other. For paid entries only the window checks this; the server checks just the free ones.
- XML `<OnClick function="Name"/>` keeps the function it finds at load: replacing the global later does not reach it,
  so use `SetScript` on the frame (this was why the talent micro button opened the stock window).
- The window redraws on `CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED` only; the layer fires it on `UNIT_LEVEL` too.
- `CancelPendingBuild` drops unsaved picks; `ClearPendingBuild` empties the trees.
- CoA classes have no glyphs: `CoACompat_Host.lua` never loads Blizzard_TalentUI or Blizzard_GlyphUI for them and
  silences FTA's ExtraGlyphSlots addon. Stock classes keep all of it. "Glyph" spells of the Runemaster are plain spells.
- Tooltip values: one name the stock client doesn't know turns a whole `${...}` into `$`. CoA's client adds `ppl1`,
  `w1`, `POWER1` and the `@s:`/`@ext:` markup; `spelltext.py` rewrites them, and the spell IDs inside texts that the
  merge moved (dbcmerge doesn't). Stock `$m1` already includes the points per level, as `CalcValue` does. The stock
  names are listed in `spelltext.py` (Wow.exe 0xACE8F8). Client only: the server doesn't read spell texts.
  Maximum mana has no stock name: texts with `POWER1` (Starcaller) count only the mana from intellect.
- The top of 19 spec trees is a free entry the server grants by itself; count those as learned.
- Unlearning costs money above level 10 (`UnlearnPriceAt`), also when changing the specialization; signature talents
  and entries with flag 0x2000 are free. The window computes the same price and asks first.

The patch-O of `_merged9` (installed 2026-12-23) is confirmed in game: links, tooltips, reset, price. So are the later ones: micro button, choices, points after a level-up, no glyph window, spell texts, second power bar, Dungeon Finder roles and queueing. Open: `worldimport.py` again for the
`spell_ascension_specialization_slot` rows (a database write: ask); about 20
missing class scripts; class description strings; the Headhunter Spear texture; Naga (race 13) has no class
left on the creation screen; NPCbots rotations for playerbots.

To try in game after installing build 48: upstream's class fixes; talents after a relog; `talents autopick`; several alts at
once; bots' gear within the autogear limits; arena teams at 70; bots below 10 accepting invitations; free class crafts;
class balance; the Well of Eternity with bots; 10 Man World and the installer's question about it.

Class resource displays (Insanity, Heat and Embers, Solar Power, the Necromancer's minion bar, ...) are in patch-O since
`_merged13` (confirmed in game 2026-12-26). How they work:

- They are CoA's files (`Interface\FrameXML\Ascension_CoAResources\`, 16 classes; the one branch per class is in
  `ClassResources.lua`). They read the stacks of auras the server puts on the player
  (`src/shared/AscensionCustomResourceData.h`). Guardian, Witch Doctor, Witch Hunter, Templar and Chronomancer have none:
  CoA leaves them off too, though it has unused files for the last two.
- `uipatch.py` maps the spell ids in them with `docs/spell-id-remap.tsv`, edits them (`RESOURCE_EDITS`), adds key bindings
  for the minion bar to `Bindings.xml` and writes `CoACompat.SpellStacks` from the Spell.dbc *in the FTA client folder*:
  a new patch-J must be installed there before patch-O is built. Maximums include talents (aura 107, modifier 31).
- `client/CoACompat/CoACompat_Resources.lua`: settings (saved in `CoACompatSettings`), `GetSpellMaxStack`,
  "is any rank known" (the server replaces a rank by the next, so the client forgets rank 1), the minion buttons.
- The second *power* (Witch Hunter and Primalist rage, Starcaller energy) is not one of these: it is Blizzard's small bar
  under the player frame (`PlayerFrameAlternateManaBar`, `AlternatePowerBar.lua`), which FTA fixes to mana. CoA picks the
  power by class (`CLASS_ALTERNATE_POWERS` in its `Constants.lua`); the end of `CoACompat_Resources.lua` does the same,
  and shows mana while a form makes the second power the main one.
- Right-click a display for its menu (lock, size, text, reset position).
- CoA's event hook (`C_Hook`) swallows its callbacks' errors; the layer puts them into `CoACompatErrorLog`.
- Test: in `_claude_tools/work`, `python uires_run.py <patch-O> 0 14`, then `14 26` (each class with auras; prints
  value/maximum, `LOGGED` lines are errors). Simulator scripts can set auras and spells: `SimAura`, `SimLearn`.

Installing SquidBots over a repack that had the older playerbots (found 2026-12-26 by rehearsing the SQL in a throwaway
MariaDB in the container: old files, then new ones, then compare with a fresh database; worth repeating):

- `Playerbots.Updates.EnableDatabases` must be 0 for release 2026-12-23: with 1 (the `.dist` default) the server stops at
  startup, as a repack has no `Data/modules/mod-playerbots`. Fixed in the `coa` branch for the next build.
- The older version dropped `playerbots_speech` and `playerbots_speech_probability`, which SquidBots needs (a missing table
  stops the server). `apply-playerbots-sql.bat` adds missing tables since FTA-Build 1dcfc57; the one in that release does not.

The bot pool (`AiPlayerbot.BotPool.*`, 2026-12-26): permanent offline bots, even over the levels, logged in for dungeon and
battleground queues. How it works: CLAUDE.md of mod-playerbots-COAFTA. In use since 2026-12-26.

SquidBots uses this module's `AscensionCoATalentData.h`, `AscensionCoATalentState.h`, `AscensionSpecialization.h`,
`AscensionSpellProgressionData.h`, `AscensionCustomClassData.h`, `AscensionTaughtAbilityData.h` and
`AscensionStarterData.h`: keep their names and functions when changing them. The spell remap does not touch creature
entries, item ids or talent entry ids, so a number in a bot rule must be identified before it is mapped.

### "TeleportTo refused" / alts left outside a dungeon

mod-individual-progression refuses teleports by character: dungeons of Outland (instance_template.parent 530) need stage 8,
of Northrend 13. For dungeons it says nothing, and the Dungeon Finder does not check it, so part of a 10 Man World raid stays
outside. It is not the player cap and no DBC. Stages are the rewarded quests 66001 to 66018. New characters raised with
`.level` have none: target each, `.ip get`, then `.ip set 10`. `.ip setbot` skips alts (only RNDBOT accounts).

### Queue and addon traps

- **Autogear gives level 1-2 gear to high level alts**: up to build 51, `RandomItemMgr::NormalizeLevel` cut the gear
  search at `AiPlayerbot.RandomBotMaxLevel`. Workaround: set it to 70. Fixed in mod-playerbots-COAFTA `coa` after
  build 51. Check the whole conf, not only the AutoGear lines.
- **Changing `RandomBotMinLevel`/`RandomBotMaxLevel` rebuilds the whole offline pool** (30 bots a minute by default);
  the log's `Bot pool: N bots still to build` shows it.
- A group of a battleground's minimum team size that queues for *that* battleground is a "premade": it waits
  `Battleground.PremadeGroupWaitForMatch` (30 min) for a premade of the other side, which bots never form. `BG:WSG ... Player (10:0)`
  in `Server.log` with plenty of bots and no game is that. Random Battleground is exempt. The installer sets 5000.
- WeakAuras dies in `Types.lua` when `CLASS_SORT_ORDER` has a class without `LOCALIZED_CLASS_NAMES_MALE` (HERO came in with CoA's
  files); it then throws `multiUnitUnits` errors for every aura. `Restore.lua` (patch-O) now takes such classes out.
- Navigation tiles loaded so far on the map you stand on: `.mmap stats`. Watch the process's private memory, not the working set:
  Windows pages the latter out when RAM is short.
- Empty battleground scoreboard: `CLASS_BUTTONS` (FTA's `WorldStateFrame.lua`) has the stock classes only and the script stops at the
  first CoA player. `CoACompat_ClassIcons.lua` adds CoA's round icons. The server's score packet was never at fault.
- Slow battleground with bots: `Player (10:0) Bot (20:24), Instances 2` means 20 of the 24 Horde bots play in two bot-only games; a game
  starts at `battleground_template.MinPlayersPerTeam` (Warsong Gulch 5) in the queue of each side.
- patch-O build with the server running takes about 7 minutes: give the PC command a 10 minute timeout.
