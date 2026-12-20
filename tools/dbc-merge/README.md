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
| `gluepatch.py` | Edits FTA's character creation screen for the CoA classes (class limit 32, buttons 11 to 32, CoA class icons) into a third client patch. |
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

The FTA client itself also has a limit: when the character creation screen opens, `Wow.exe` picks
a random class for the race from a 10-slot array on the stack (function `0x4E0F50`), and more classes
overrun it and crash the client. `exepatch.py` writes a patched copy (it checks the input's SHA-1 and
every original byte first, and never changes the input). Start the game with the copy:

```bash
python exepatch.py "FTA Client/Wow.exe" "FTA Client/Wow-CoA.exe"
```

The merge is deterministic: the same inputs give the same files and the same new IDs. If the inputs
change (a new FTA or CoA DBC), new IDs can change too, and the code must follow the new remap.
