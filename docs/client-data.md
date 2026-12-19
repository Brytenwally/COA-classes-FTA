# Client data (DBC) for the CoA classes

What the CoA classes need from the client files, found by reading the CoA and FTA source.
The DBC files themselves were not inspected: row counts and columns still need checking against
the real files.

## 1. Files the FTA server loads at startup (`DataDir/dbc`)

FTA and CoA load the same set of DBCs with the same column layouts. These must hold the CoA rows:

| File | Why |
|---|---|
| `Spell.dbc` | every CoA class spell (IDs mostly 300000 to 810000, some 1100000 to 1500000) |
| `ChrClasses.dbc` | rows for classes 12 to 32; character creation is refused without them |
| `CharStartOutfit.dbc` | starting gear per race, class and gender |
| `SkillLine.dbc`, `SkillLineAbility.dbc`, `SkillRaceClassInfo.dbc` | class skill lines, spellbook tabs, which class gets which skill |
| `gtChanceToMeleeCrit.dbc`, `gtChanceToMeleeCritBase.dbc`, `gtChanceToSpellCrit.dbc`, `gtChanceToSpellCritBase.dbc`, `gtOCTRegenHP.dbc`, `gtOCTRegenMP.dbc`, `gtRegenHPPerSpt.dbc`, `gtRegenMPPerSpt.dbc`, `gtOCTClassCombatRatingScalar.dbc` | indexed by class ID in both cores, so they need rows for classes up to 32; without them crit from stats, regen and rating conversion read 0 for the new classes |
| `SpellCastTimes`, `SpellDuration`, `SpellRange`, `SpellRadius`, `SpellCategory`, `SpellRuneCost`, `SpellDifficulty`, `SpellItemEnchantment`, `SpellShapeshiftForm`, `SpellFocusObject`, `SummonProperties` | rows the CoA spells point to |
| `CreatureFamily`, `CreatureDisplayInfo`, `CreatureDisplayInfoExtra`, `CreatureModelData`, `ItemDisplayInfo` | pets, summons, forms and weapon visuals the classes use |
| `Talent.dbc`, `TalentTab.dbc` | only if the talents use Blizzard's talent frame (see section 4) |

`Spell.dbc`: CoA also reads columns 13 and 15 (shapeshift masks for forms 33 to 64). FTA loads the same
file but ignores those columns. Tinker Mechsuit (form 49) and Venomancer Spider and Beetle (52, 53) need
64-bit shapeshift masks in FTA (not ported).

## 2. Files CoA's class code opens directly

| File | Used for | State on FTA |
|---|---|---|
| `SpellCharges.dbc`, `SpellChargesCategory.dbc` | charge counts and recovery | read by the module, feed FTA charge pools |
| `SpellRank.dbc` | rank chains of every ranked class spell; CoA refuses to start without it | not read by FTA yet: port it, or add `spell_ranks` rows |
| `SpellAffect.dbc` | which spells a spell mod changes (families 31 to 35) | not read by FTA yet |
| `CharacterAdvancement.dbc`, `CharacterAdvancementEssence.dbc`, `CharacterAdvancementClassTypes.dbc`, `CharacterAdvancementTabTypes.dbc`, `ChrSpecs.dbc` (+ `ChrClasses.dbc`) | talents, specializations, talent point budgets | needed once the talent system is ported |

## 3. Not needed for the classes

These belong to other CoA systems: `SkillCard`, `SealedCardCosts`, `SpellTags`, `SpellTagTypes` (Hero /
Wildcard), `MysticEnchant`, `VanityCollection`, `Appearances`, `ItemAppearances`, `AppearanceCategories`
(transmog / store), `ItemStat`, `ItemAddon` (item scaling), `QuestTemplateScaling`, `NPCTrainer`
(Warcraft Reborn).

## 4. Talents and the talent UI

CoA does not use Blizzard's talent system. Its talents are Ascension's Character Advancement: the data
comes from the `CharacterAdvancement*` and `ChrSpecs` DBCs, and the client UI talks to the server with
custom opcodes (`SMSG_CHARACTER_ADVANCEMENT_*` 0x0725 to 0x072C, `CMSG_CUSTOM_ASCENSION_POINT_SPEND_REQUEST`,
...). A stock 3.3.5 client does not know these opcodes. CoA also streams spell row corrections to its client
at login (`SMSG_PATCH_SPELL` and others). A client without CoA's extension needs those corrections in its
own `Spell.dbc`.

Class spells by level are in CoA's code (`AscensionCustomClassData.h`, 853 grants; rank levels in
`AscensionSpellProgressionData.h`). They do not depend on the Character Advancement files.

### FTA's client

FTA uses a modified 3.3.5 client, not CoA's. So:

- the Character Advancement UI and its opcodes are not available: talents need another way to the client
  (Blizzard's talent frame fed by `Talent.dbc` / `TalentTab.dbc`, or an addon);
- the spell corrections CoA streams at login must be written into the client's `Spell.dbc` (and
  `SkillLineAbility.dbc` for the spellbook) when the client MPQ is built.

### What the real files show

Checked against the CoA server's `Data/dbc`, the FTA repack's `Data/dbc` and both clients:

- FTA's `ChrClasses.dbc` has the 10 stock classes. CoA's has all 32, with class tokens (`BARBARIAN` ...
  `SPIRITMAGE`) and spell families 18 to 38 matching the FTA core.
- CoA's per-class gt tables have 32 classes (3200 rows); FTA's have 11 (1100).
- CoA's `Talent.dbc` has no real trees for classes 12 to 32. Its tabs 450 to 453 (classes 12 and 13)
  are leftovers: every talent sits in tier 0. The real talents are the 10255 rows of
  `CharacterAdvancement.dbc`: per class, 3 spec tabs and the shared tab 87 (classes 15, 20, 25, 26, 27, 29
  and 31 have a fifth tab), 117 to 179 talents and 24 to 49 abilities bought with points. That does not fit
  the stock talent frame (3 tabs, 40 buttons each).
- CoA's talent UI is built into its client (`Extensions.dll` and its MPQs), not a loose addon. CoA's client
  also ships `Data/Content/CharacterAdvancementData.json` and `SpellRankData.json`.
- FTA already has a server-to-client UI channel: Eluna with AIO (`lua_scripts/AIO_Server` on the repack,
  `Interface/AddOns/AIO_Client` in the client, used by `AshenBotUpgrade`). A talent UI can reach the FTA
  client through it.
- `Spell.dbc`: FTA 54299 rows, CoA 213453 rows, same 234 columns.

## 5. Merging with FTA's own client data

The tools in [`tools/dbc-merge`](../tools/dbc-merge/README.md) merge CoA's server DBCs into FTA's. The rule:
**FTA IDs have precedence.** A CoA row keeps its ID when FTA does not use that ID. When FTA uses the ID
for something else, the CoA row gets a new ID, and every reference to it is rewritten, in the DBCs and in
this module's code.

### Result

| Table | FTA rows | CoA rows added | CoA rows moved to new IDs |
|---|---|---|---|
| Spell | 54,299 | 163,652 | 2,659 (new IDs 691000 to 693658) |
| SpellIcon | 44,927 | 6,851 | 246 |
| SpellVisual / SpellVisualKit / SpellVisualEffectName | 15,759 / 15,621 / 10,038 | 13,953 / 21,382 / 14,802 | 487 / 750 / 816 |
| SpellVisualKitModelAttach | 5,281 | 4,530 | 686 |
| SpellItemEnchantment | 3,046 | 15,297 | 84 |
| SpellDifficulty | 581 | 3,365 | 115 |
| SkillLine | 153 | 783 | 46 |
| SpellShapeshiftForm | 32 | 42 | 13 |
| ChrClasses | 10 | 21 (classes 12 to 32) | 0 |
| SkillLineAbility / SkillRaceClassInfo | 10,559 / 245 | 14,895 / 182 | rows for classes 12 to 32 only |
| CharBaseInfo / CharStartOutfit | 190 / 460 | 210 / 499 | rows for classes 12 to 32 only |
| gt tables (crit, regen, rating scalar) | 11 classes | blocks of classes 12 to 32 | none |

Smaller tables (durations, ranges, radii, cast times, categories, rune costs, missiles, summon properties,
creature families, override spell data, power display, talents) are merged the same way; `summary.txt` in
the output lists them all. The CoA-only tables the classes use (Character Advancement, `ChrSpecs`,
`SpellRank`, `SpellAffect`, `SpellCharges`, `SpellCustomAttr`, ...) are copied with their spell IDs
rewritten.

How the rows were chosen:

- Identical rows are shared. CoA rows with a free ID are added as they are.
- A CoA row whose ID FTA uses for something else is added under a new ID only if something that is added
  refers to it (a CoA class spell, a triggered spell, a visual, an icon, ...). The rest are left out.
- A CoA spell with the same ID and the same name as FTA's spell is treated as the same spell: FTA's row is
  used (16,132 spells, mostly Blizzard spells that CoA retuned). Only two of them belong to a CoA class
  family in CoA's data (Plate Mail and Celestial Steed); both are harmless with FTA's row.
- New IDs follow the order of the CoA IDs, so a run of consecutive CoA IDs (a rank chain) stays a run.

The check (`verifymerge.py`) finds no changed or missing FTA row, no duplicate ID, and no reference to a
missing row beyond those the FTA and CoA files already have (most are CoA visuals that point at its HD
tables, which FTA does not have).

### Code

[`spell-id-remap.tsv`](spell-id-remap.tsv) lists every moved spell (CoA ID, new ID). 1,105 of them appear in
the module code; their 2,736 occurrences were checked one by one:

- 2,671 are spells and now use the new ID. This includes the two collisions found earlier from the source:
  502623 and 502626 (Runemaster ranks; FTA's lockpick and item spells keep those IDs).
- 65 stay as they are because the number is not a spell there: CoA creature entries that share the number
  of a summon spell (Tinker beacons and turrets, Cultist tentacles, Necromancer champions, the Ranger decoy,
  the Stormbringer air elemental) and the battleground flag aura 23335.
- Range checks on rank chains (`id >= A && id <= B`) still hold, because moved chains keep their order.
- `ScalingBaseSpells` is searched with `std::lower_bound`; it was sorted again and now has a
  `static_assert` that it stays sorted.

### Client patch

`tools/dbc-merge/buildpatch.py` packs the merged DBCs into a patch MPQ. It takes only the 41 tables the
merge changed; CoA's own tables (CharacterAdvancement, SpellCharges and the rest) stay server-only because
the FTA client never reads them. Before writing, it checks that the FTA client's DBC patch (`Patch-I.mpq`)
holds the same files the merge started from: it does, for all 41 tables, so the patch drops no client
change.

The result is `patch-J.mpq` (20.8 MB). It goes in the client's `Data` folder: it loads after FTA's
`Patch-I.mpq`, and no later FTA patch holds these tables. The client also needs the class support that
the modified client provides; the DBCs alone do not add classes to an unmodified `Wow.exe`.

### Art patch

`tools/dbc-merge/artpatch.py` builds `patch-K.mpq` with CoA's art for the merged rows. It starts from the
spell icons (SpellIcon), spell effect models (SpellVisualEffectName) and talent backgrounds (TalentTab)
of the rows FTA did not have, and follows each model's `.skin`, external `.anim`, texture and particle
model files. A file the FTA client already has is never replaced; the rest comes from the CoA archive
with the highest priority.

| | Files |
|---|---|
| Packed (682 MB) | 22,574 |
| Already in the FTA client, left alone | 4,074 |
| In neither client | 621 |

The packed files come mostly from CoA's `patch-N` (12,377, spell effects), `patch-I` (5,471, icons),
`patch-WC2` (2,865), `patch-U` (834) and `patch-TA` (656). All 5,220 models are WotLK M2s (version 264).
Every packed file was read back and matches its CoA source.

The 621 missing files are CoA's own gaps: 432 models and 62 icons whose paths CoA's client does not
have either (some with typos such as `.blp.blp`), about 25 models whose texture names are cut short in
CoA's files, 73 `.anim` files, and the 16 talent backgrounds of 4 tabs (CoA draws talents with its own
UI). `patch-K.mpq.missing.txt` lists each one with the row or model that asked for it.

`patch-K.mpq` goes in the client's `Data` folder next to `patch-J.mpq`.

### Still to do

- Art the patch does not cover: sounds (SpellVisualKit names SoundEntries rows, which are not merged),
  the models of CoA's summoned creatures and shapeshift forms (CreatureDisplayInfo, not merged) and the
  621 files in neither client (`patch-K.mpq.missing.txt`).
- Not merged yet: `SpellChainEffects` (packed records with a string; no shared IDs, so it can be appended)
  and CoA's HD tables.
- World DB rows that name spells (`spell_ranks`, `spell_proc`, `spell_bonus_data`, trainers,
  `playercreateinfo_spell`, ...) need the same remap when they are imported. FTA's `spell_dbc` table must
  also be checked for IDs in 691000 to 693658.
- The CoA creatures the classes summon (entries 50036, 500360, 500464, ...) must exist in FTA's world DB,
  and their entries checked against FTA's own creatures.
- CoA's spell IDs go up to 13,977,920. The server and the client size their spell lookup tables by the
  highest ID (about 112 MB of pointers on a 64-bit server).
