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

FTA ships its own DBC edits (`apps/` in AzerothCore_FTA: about 60 tools; they touch `Spell`, `SkillLineAbility`,
`Talent`, `TalentTab`, `ChrRaces`, `CharSections`, `CreatureDisplayInfo` and others). The server folder and
the client MPQ need the FTA edits and the CoA rows together.

Known spell ID collisions from the source code:

- 502623: FTA lockpick game spell, and a Runemaster rank (chain 801087).
- 502626: FTA item spell (`item_custom_spells.cpp`), and a Runemaster rank (chain 801087).

A full collision check needs both DBC sets side by side.
