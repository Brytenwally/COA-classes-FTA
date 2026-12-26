# Preparing for the big FTA update (January or February 2027)

Status 2026-12-26: **paused by the owner** after step 1, to work on bugs first.

## What the owner knows about it

- It changes many systems, the core included. New races, spells and client patches; no new classes.
- The repack comes first, the source later: a folder to download, not a git repository.
- Characters usually carry over, but that is not certain. No early copy, and no requests to the author.

## What follows from that

- Do not install the new repack over the current server until its source is out: his `worldserver.exe` does not have
  our classes. Look at it in a separate folder; the data merge can already be tried then.
- The source must belong to the same repack version as the binaries and data.
- Test with a copy of the character database first. D: on the PC had about 19 GB free: make room for a second server.

## Plan

1. **Done.** Branch `fta-original` in AzerothCore_FTA: only FTA's untouched code (`ace61ef`), never developed on, never
   built. The one exception to the main-only rule, approved by the owner. A label (git tag) was refused with HTTP 403
   in the same push; the branch alone went through. The tag is not needed.
2. **Done.** `tools/fta-update/import_source.py` puts a downloaded source folder on that branch as one commit (deleted files
   too; skips `.git` folders, build output, our modules, new `.conf` files; keeps line ends as they were).
   `tools/fta-update/overlap.py` reports, before merging, the conflicts, deleted files, numbers used twice and fixes
   FTA now has too. Test: `python3 tools/fta-update/test_fta_update.py`. Tried on the real core: his source exported with
   `git archive` and imported again showed only the four files edited for the trial.
3. **Open.** Keep the original FTA files (DBCs, client patches, a clean world database). The owner should keep the download
   of the current repack.
4. **Open.** Stable spell numbers: `dbcmerge.py` hands out new IDs from scratch (`new_id`, then step 6 of `main` sorts them), so
   one new FTA spell can shift many of ours. Wanted: read the previous merge's `remap/*.tsv`, keep every number FTA does
   not use now, give new ones only to rows that collide, and write a list of changed numbers for the code and for saved
   characters.
5. **Open.** One command for the whole data merge. Order: code IDs, `dbcmerge`, `verifymerge`, `spelltext`, `aurafix`,
   `attachfix`, `buildpatch` (J), `artpatch` (K), `gluepatch` (L), `itempatch` (N), `worldimport`, `talentdata`, `uipatch`
   (O). It must stop when FTA's new client has a patch named J, K, L, N or O, and when changed numbers occur in our code.
   `uipatch.py` reads the installed Spell.dbc and `docs/spell-id-remap.tsv`: both must come from the new merge.
6. **Open.** New races: read them from FTA's `CharBaseInfo.dbc` instead of the fixed `NEW_RACES` lists in the merge tools.
7. **Open, after the current build is tested in game.** Move our code out of FTA's files. 96 of his files have about 6,200
   of our lines, most in Unit, SpellEffects, Player, SpellAuraEffects, SpellInfo and Spell.
8. **Open.** A test checklist per class.

## When the source arrives

```bash
git -C <core> fetch origin fta-original:fta-original
python3 tools/fta-update/import_source.py <core> <downloaded folder> "FTA <version> source, <date>"            # look
python3 tools/fta-update/import_source.py <core> <downloaded folder> "FTA <version> source, <date>" --commit
python3 tools/fta-update/overlap.py <core> --out report.md
```

Look through the listed settings files for passwords (the repository is public), push `fta-original`, then merge it into
`main` with the report at hand, build, and redo the data merge.

The trial changed one line in forty or so of four large files and gave 8 conflicts. That only proves that the tools work;
it says nothing about the size of the real update.

## Learned

- Do not run the DBC merge on the PC while the server and game run: 16 GB of memory, of which the worldserver takes about 9.
