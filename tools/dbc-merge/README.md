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
| `artpatch.py` | Packs CoA's icons and models for the merged rows into a second client patch. |
| `buildpatch.py` | Packs the tables the merge changed into a client patch MPQ and checks it. |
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

Then the art patch, from both clients' `Data` folders (it writes a `.files.tsv` and a `.missing.txt` next to
the patch):

```bash
python artpatch.py "FTA/Data/dbc" merged/dbc "FTA Client/Data" "CoA Client/Data" patch-K.mpq
```

The merge is deterministic: the same inputs give the same files and the same new IDs. If the inputs
change (a new FTA or CoA DBC), new IDs can change too, and the code must follow the new remap.
