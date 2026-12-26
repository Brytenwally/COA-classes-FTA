# DBC merge (CoA classes into FTA)

Python 3 scripts that merge Conquest of Azeroth's server DBCs into From The Ashes' DBCs. They need no extra
packages. Run them on the machine that has both data folders; this repository never holds game data.

The rule: **FTA IDs have precedence.** A CoA row keeps its ID when FTA does not use it; when FTA uses the
ID for something else, the CoA row gets a new ID and every reference to it is rewritten.
[`docs/client-data.md`](../../docs/client-data.md) (section 5) has the results.

| Script | What it does |
|---|---|
| `dbcmerge.py` | Builds the merged DBCs and the remap tables. Reads only; writes into the output folder. |
| `verifymerge.py` | Checks a merge: FTA rows unchanged, no duplicate IDs, no new broken references. |
| `fkscan.py` | Lists which columns look like references to which tables (used to check the reference map). |
| `artpatch.py` | Packs the art the classes use (icons, effects, sounds, form and summon models) into a second client patch. |
| `buildpatch.py` | Packs the tables the merge changed into a client patch MPQ and checks it. |
| `exepatch.py` | Writes a copy of the FTA client's `Wow.exe` whose random class pick holds 31 classes instead of 10 (the client crashed on the character creation screen). |
| `freecrafts.py` | Makes the classes' crafting spells do what the crafted item did, without item, reagents or cost. Run it on the server's and on the client's Spell.dbc. |
| `gluepatch.py` | Edits FTA's character creation screen for the CoA classes (class limit 32, buttons 11 to 32, CoA class icons) into a third client patch. |
| `worldimport.py` | Builds the world database rows of the classes (character creation, class stats, trainer lists, spell rows, pets and summons) from CoA's database snapshot, with the merge's new IDs, plus character creation for FTA's own races. Reads FTA's world database only. Pass `code_ids_mapped.txt` (the remapped IDs), not `code_ids.txt`. |
| `worldapply.py` | Backs up the tables the import changes, then applies it to FTA's world database in one transaction. |
| `itempatch.py` | Builds the client patch (`patch-N.mpq`) and the server Item tables for the classes' starter gear, CoA's item looks under new IDs where FTA uses theirs. |
| `sqldump.py` | Reads a mysqldump file (plain or .gz) without a MySQL server; used by `worldimport.py`. |
| `dbclib.py` | WDBC reader and writer used by the others. |
| `mpqlib.py` | MPQ reader and writer (format 1 archives, zlib), checked against StormLib. |

## Run

`code_ids.txt` is every number in this module's code, one per line or space separated. CoA spells among
them are always merged in. In a checkout of this repository (Git Bash on Windows):

```bash
grep -rhoE '\b[0-9]{3,7}\b' src --include=*.cpp --include=*.h | sort -un > code_ids.txt
```

Then, with the FTA and CoA `dbc` folders:

```bash
python dbcmerge.py "FTA/Data/dbc" "CoA/Data/dbc" code_ids.txt merged
```

Races and classes on the character creation screen (`CharBaseInfo.dbc`): every race offers the 21 CoA
classes, FTA's own races (Goblin, Broken, Tuskarr, Worgen, Void Elf, Dark Iron Dwarf, High Elf, Eredar)
included; for those races the merge also adds the skill rows that let the CoA classes have their racials,
languages and riding. The stock classes (Warrior to Druid) are dropped from the screen; pass
`--keep-stock-classes` to `dbcmerge.py` and `gluepatch.py` to keep them (and set
`CoAClasses.DisableStockClasses = 0` on the server).

```bash
python verifymerge.py "FTA/Data/dbc" "CoA/Data/dbc" merged
```

The output folder gets:

- `dbc/`: the merged tables. Copy them over the server's `DataDir/dbc` (keep a backup) and pack them into
  the client patch as `DBFilesClient\<name>.dbc`.
- `remap/<Table>.tsv`: CoA rows that got a new ID (`coa_id`, `new_id`, CoA name, FTA name).
  `remap/spell_ids_in_code.tsv` is the part of the spell remap that appears in the module code.
- `remap/spell_same_name_kept_fta.tsv`: CoA spells that are FTA's spell with changes; FTA's row is used.
- `summary.txt`: rows per table.

Then the client patch, with the FTA client's own DBC patch as a check:

```bash
python buildpatch.py "FTA/Data/dbc" merged/dbc patch-J.mpq --client-patch "FTA Client/Data/Patch-I.mpq"
```

Put `patch-J.mpq` in the client's `Data` folder. It must load after the client's own DBC patch.

For the classes' own creatures, list their CoA displays as seeds (`CreatureDisplayInfo <id>` per line,
from CoA's world DB) and pass the file as a fifth argument to `dbcmerge.py`.

Then the art patch. It reads the merge output and the module's numbers after the remap
(`code_ids_mapped.txt`), and `--summons` takes the class creatures with their merged display IDs
(`display`, `entry`, `name` columns, as in `docs/class-creatures.tsv`). `--entries-out` writes the
creature entries the class spells summon, to look them up in CoA's world DB:

```bash
python artpatch.py merged code_ids_mapped.txt "FTA Client/Data" "CoA Client/Data" patch-K.mpq --summons class-creatures.tsv
```

Then the character creation screen. FTA's screen stops with "Too many classes! Update
MAX_CLASSES_PER_RACE" once the client has more than 10 classes. `gluepatch.py` takes FTA's own
`CharacterCreate.lua` from the FTA client, edits it (each edit must match exactly once) and packs it
with CoA's round class icon sheet. The patch must load after the archive the file came from
(`Patch-I.mpq` today):

```bash
python gluepatch.py "FTA Client/Data" "CoA Client/Data" patch-L.mpq
```

It also hides the stock class buttons and moves the CoA rows into their place (`--keep-stock-classes`
keeps them). Our own patches (J, K, L, N) are skipped when it looks for FTA's file.

The FTA client itself also has a limit: when the character creation screen opens, `Wow.exe` picks
a random class for the race from a 10-slot array on the stack (function `0x4E0F50`), and more classes
overrun it and crash the client. `exepatch.py` writes a patched copy (it checks the input's SHA-1 and
every original byte first, and never changes the input). Start the game with the copy:

```bash
python exepatch.py "FTA Client/Wow.exe" "FTA Client/Wow-CoA.exe"
```

Then the world database. `worldimport.py` reads CoA's clean database snapshot (in the CoA repack:
`Database/Clean/databases.sql.gz`), the merge output, FTA's own DBCs and FTA's world database (through
`WorldDatabaseInfo` in `worldserver.conf`, read only). `script_names.txt` lists the script names the
module registers, so that only spells and creatures whose script exists get one:

```bash
{ grep -rhoE 'Register(SpellScript|SpellAndAuraScriptPair|CreatureAI|GameObjectAI)\s*\(\s*[A-Za-z_0-9]+' src | sed -E 's/.*\(\s*//'; grep -rhoE 'RegisterSpellScriptWithArgs\s*\([^,]+,\s*"[^"]+"' src | sed -E 's/.*"([^"]+)"/\1/'; grep -rhoE '(Creature|Spell|GameObject|Item|AreaTrigger)Script\s*\(\s*"[^"]+"' src | sed -E 's/.*"([^"]+)"/\1/'; } | sort -u > script_names.txt
```

```bash
python worldimport.py "CoA Server/Database/Clean/databases.sql.gz" merged "FTA/Data/dbc" code_ids_mapped.txt script_names.txt "FTA/configs/worldserver.conf" merged/world ../../src/shared/AscensionStarterData.h
```

The last argument (optional) is the module's starter data: the starter gear it lists comes in as
`item_template` rows, for the items FTA does not have. CoA's starter gear is mostly CoA's own items.

Run `itempatch.py` before it, so that the items get the item looks it moved:

```bash
python itempatch.py ../../src/shared/AscensionStarterData.h "FTA/Data/dbc" "FTA Client/Data" "CoA Client/Data" merged
```

The FTA client needs an `Item.dbc` row for each new item (it draws worn items from it) and the
`ItemDisplayInfo` row of its look. FTA uses most of the CoA looks' IDs for other looks (a hammer where CoA
has cloth pants), so those looks come in under new IDs from 900000; `remap/ItemDisplayInfo.tsv` lists them
and `worldimport.py` writes them into `item_template.displayid`. It writes `merged/client/patch-N.mpq`
(the two tables and the looks' icons, models and textures; FTA's client already has a `Patch-M.mpq`) and
`merged/items_dbc/` (FTA's server `Item.dbc` and `ItemDisplayInfo.dbc` with the same rows, for the
server's `dbc` folder).

It writes `merged/world/coa_world_import.sql` and `report.txt` (what it left out and why). FTA keeps
precedence: only classes 12 to 32, only class spells that came from CoA, only creatures FTA has no
entry for, and never a key FTA already has. Start positions come from FTA's own rows for each race.
The first run saves the keys FTA had in `fta_baseline.json`; later runs use it, so the SQL can be
rebuilt and applied again (it replaces only its own rows). Keep that file with the database.

The SQL also widens `creature_template.family` to `smallint unsigned`, as CoA has it: CoA's pet
families go past 255. FTA's core reads it as 16 bits from the commit that came with this.

```bash
python worldapply.py "FTA/configs/worldserver.conf" merged/world/coa_world_import.sql
python worldapply.py "FTA/configs/worldserver.conf" ../../sql/coa_world_rules.sql
```

It writes `backup_world_<time>.sql` (the whole of every table the import touches) next to the SQL
first. Restart the worldserver afterwards. CoA has no trainers of its own classes: a CoA-class player
at any class trainer gets their class's list (FTA core, `ObjectMgr::GetTrainerFor`).

The merge is deterministic: the same inputs give the same files and the same new IDs. If the inputs
change (a new FTA or CoA DBC), new IDs can change too, and the code must follow the new remap.
