# Talents and specializations: porting CoA's Character Advancement

Goal (the user's choice): CoA's own talent window on FTA's client, as close to CoA as possible.

## How CoA does it

- **Server** (azerothcore-wotlk-coa, read-only): `src/server/coa/AscensionCoATalentData.*` (loads the
  CharacterAdvancement DBCs: entries with class, spec, AE/TE costs, level, up to 3 rank spells, required
  entries, tab investment gates; specs with identity/signature entries; per-level AE/TE budgets),
  `AscensionCoATalentState.*` (known entries, spent points, payload encoding, spec switch, unlearn and purge
  prices), `AscensionSpecialization.h` (the API other code and SquidBots call), and the talent part of
  `AscensionCompat.cpp` (about lines 2000-3300: known entries, budgets, purge/refunds, upload handling,
  per-spec stored builds and action bars). Class talent effects are in the per-class files
  (`AscensionBloodmageTalents.cpp` ...).
- **Client to server**: custom opcodes `CMSG/SMSG_CHARACTER_ADVANCEMENT_*` (known entries, credits, purge
  result, upload). Only CoA's client knows them.
- **Client**: the window is Lua/XML in CoA's `patch-B.MPQ`, on a large framework CoA backported into its
  3.3.5 client, and on about 100 built-in functions from `Extensions.dll` (`C_CharacterAdvancement.*`,
  `C_ClassInfo.*`, ...). FTA's client has neither.

## What the window needs (`tools/ui-port/uideps.py`)

Run on the PC: `python uideps.py "COA Client" "FTA Client/From_The_Ashes_Client" <out>` (output in
`_claude_tools\work\uideps2`). With the default boundary (CoA's SharedXML, FrameXML\Util,
FrameXML\CharacterAdvancement, FrameXML\Data, the talent addons and `Descension_Collections`):

- **118 CoA files, 2.1 MB**, none of which FTA's client already has:
  - the window: `Descension_CoATalents` (8 files), `Descension_TalentUI` (2), `Descension_Collections` (host
    frame, 2), `FrameXML\CharacterAdvancement\` (7), `FrameXML\SpecializationMenu.*`,
    `FrameXML\Data\CharacterAdvancement.lua`, `FrameXML\Util\{CharacterAdvancement,CharacterAdvancementCost,
    Specialization,Talent,TalentLoadout}Util.lua`;
  - CoA's framework (SharedXML): Mixin, CallbackRegistry/EventRegistry, Pools, LayoutFrame, NineSlice,
    Backdrop, ScrollList/HybridScrollFrame, TabSystem, SharedPanelTemplates/SharedTemplates, fonts, Enum,
    SharedConstants, SoundKit, AtlasInfo (665 KB), utilities (Anchor, Color, Frame, Function, Grid, Table,
    Texture, Time, Timer, Vector, ...);
  - FrameXML\Util files reached through broad helpers (C_Quest, C_LFG, C_Keystones, MysticEnchant*,
    VanityCollection, ...): to trim. `GlobalOverwrites.lua` replaces stock functions: take only what is needed.
- **73 built-ins from CoA's DLL** to write in Lua: `C_CharacterAdvancement`, `C_ClassInfo`, `C_BuildEditor`,
  `C_BuildCreator`, `C_Config`, `C_Realm`, `C_Logger`, `C_Wildcard`, `IsSpellIDKnown`, `GetSpellDescription`,
  `IsPassiveSpellID`, `Internal_CopyToClipboard`, ... (the rest stub out: Mystic Enchants, LFG, keystones).
- **About 100 interface strings** CoA's client loads from outside its Lua (`COA_CA_TITLE`, `ACTIVATE_TALENTS`,
  `TALENT_FRAME_*`, `ERROR_HANDLER_*`, role names, ...): define in the compatibility layer.
- **75 names in other CoA files**: CoA's changed stock files (`Constants.lua` constants, `GameTooltip.lua`
  helpers, `UIParent.lua` `*_LoadUI` loaders, `LibStub`, `IconSelectorFrameTemplate`, ...) and other CoA
  systems (Wildcard, build creator, inspect, mythic+): define or stub.

CoA's client files are never committed here: the tools read them from the user's CoA client and pack them
into a client patch on the PC.

## Plan

1. **Server port** (mod-coa-classes): CoA's talent data, state and spec logic, with the CoA core's function
   names (`GetAscensionActiveSpecialization`, `GetAscensionKnownTalentEntries`, `SetAscensionTalentRank`, ...)
   so SquidBots can use them. Transport: addon messages (whisper channel, our prefix), carrying the same
   payloads as CoA's opcodes.
2. **Client data**: a tool writing the talent trees (CharacterAdvancement*, ChrSpecs, essence budgets) from
   the merged DBCs as Lua tables.
3. **Compatibility layer** (an addon loaded before the window): the framework subset, the strings, the
   `C_*` built-ins in Lua over the data tables and the addon-message transport, stubs for other systems.
4. **The window**: CoA's files on that layer, packed with the layer into `patch-O.mpq`; a way to open it
   (key binding and micro button, as on CoA).
5. Test on the PC; then the installer and `make-package.bat` take patch-O.

## Server port (step 1)

`src/engine/CoAClassService.cpp` is CoA's `AscensionClassService` (`AscensionCompat.cpp` lines 936 to 4237,
with the helpers before it and the `AscensionSpecialization.h` functions after it), copied as one unit:
class spells by level (`SynchronizeProgression`), automatic and paid talents, taught abilities, talent
replacements, the 20 specialization slots, stored builds and action bars per spec, reset credits and unlearn
costs. `src/shared/AscensionCustomClassData.h` and `AscensionTaughtAbilityData.h` come from CoA with the
merge's spell remaps. The talent entries are read at startup from the server's `dbc/` folder
(`CharacterAdvancement*.dbc`, `ChrSpecs.dbc`, `ChrClasses.dbc`, written by the DBC merge with remapped spells).

Changed from CoA:

- Cut: Wildcard and Freepick builds, class tuning auras (CoA's balance auras), the starter kit and baseline
  (`CoAClassBaseline.cpp` does those).
- CoA's core keeps action buttons of not-yet-known spells and batches bar updates; FTA's core has neither,
  so `CoAActionBars` in the file stands in (buttons go to the highest known rank).
- Higher spell ranks: CoA sells them as Books of Ascension; here `CoAClasses.AutoProgression = 1` (default)
  teaches them on level up.
- The slot spells (979993 and on) need `spell_script_names` rows for `spell_ascension_specialization_slot`;
  the next `worldimport.py` run takes them, as the module now registers that script.

Transport. CoA's opcodes become addon whispers from the player to themselves, prefix `COA1`, fields split by
tabs. The bodies are CoA's packet bodies, hex-encoded.

| Direction | Message | CoA opcode |
| --- | --- | --- |
| server to client | `COA1 A part parts hex`: active slot, slot count | SMSG_CHARACTER_ADVANCEMENT_ACTIVE_SPEC |
| server to client | `COA1 K ...`: known entries | SMSG_CHARACTER_ADVANCEMENT_KNOWN_ENTRIES |
| server to client | `COA1 C ...`: reset credit (type, count), one message per type | SMSG_CHARACTER_ADVANCEMENT_CREDITS |
| server to client | `COA1 U ...`: upload result (result, learn, entry, rank strings/ints) | SMSG_CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT |
| server to client | `COA1 P ...`: unlearn result | SMSG_CHARACTER_ADVANCEMENT_PURGE_TALENTS_RESULT |
| server to client | `COA1 I ...`: inspect result | SMSG_INSPECT_CHARACTER_ADVANCEMENT_RESULT |
| client to server | `COA1 q`: send the state again | (CMSG_SET_ACTIVE_MOVER on CoA) |
| client to server | `COA1 u part parts hex`: known-entries upload, 200 hex digits a part, up to 64 parts | CMSG_CHARACTER_ADVANCEMENT_KNOWN_ENTRIES |
| client to server | `COA1 r`: unlearn all talents | CMSG_UNLEARN_TALENTS |
| client to server | `COA1 l roles`: the Dungeon Finder roles the player chose (1 leader, 2 tank, 4 healer, 8 damage) | (CMSG_LFG_JOIN) |
| client to server | `COA1 i guidhex`: inspect | (CoA's inspect request) |

The state is sent on the first update in the world after login, and whenever the client sends `q`.
Switching the specialization is an upload with the new spec's entries, as on CoA.

## Client data (step 2)

`tools/ui-port/talentdata.py` writes the talent trees as Lua tables, from the merged server DBCs (the same
files the server reads, so the client and the server agree on IDs and remapped spells):

    python talentdata.py <merged dbc folder> <output folder>

Output: `CoATalentData.lua` (`COA_TALENT_DATA.ClassTypes`, `TabTypes`, `Specs`, `Essence[classId][level] =
{ae, te}`), one `CoATalentData_<Class>.lua` per class filling `COA_TALENT_DATA.Entries[ID]` with CoA's
entry keys (ID, Class, Tab, Type, Name, Icon, Spells, AECost, TECost, RequiredLevel, RequiredIDs,
RequiredAE/TEInvestment, Flags, Group, PositionX/Y, SizeX/Y, ConnectedNodes, NodeType, Color, Anchor,
ParentNode, Distance, Column, Row, plus ClassID, TabID, SpecID), and `CoATalentData.files` (load order).
Entries are kept and their SpecID found as the server does (`ChrSpecs` by class token and tab token; the
shared Class tab, 87, has SpecID 0). Specs are kept for the custom classes only. On the merged DBCs: 3,616
entries, 70 specs, 21 classes, about 1.85 MB. `test_talentdata.py` checks the tool on synthetic DBCs and
loads the result in `lua5.1`.

`COA Client/Data/Content/CharacterAdvancementData.json` is out of date (only part of it matches the DBC);
it served only to decode the DBC's layout. `CharacterAdvancement.dbc` (179 fields, 692 bytes a row, byte
offsets; strings are offsets into the string block, and offset 0 is a real string, as the server reads it):

| Offset | Field | Offset | Field |
| --- | --- | --- | --- |
| 0 | ID | 120, 124 | Column, Row |
| 4 | Type (string) | 128, 132 | class type, tab type |
| 8-16 | RequiredIDs (3) | 152, 156 | RequiredAE/TEInvestment |
| 20-36 | Spells (5) | 188 | Name (enUS; localized block) |
| 56, 60 | AECost, TECost | 256, 260 | Icon, Description |
| 64, 68 | Quality (string), QualityCost | 398-410 | PositionX/Y, SizeX/Y (floats, unaligned) |
| 104 | level (the server's) | 415-435 | ConnectedNodes (6 uint32, unaligned) |
| 112 | level on spec nodes; RequiredLevel = the larger | 479 | Flags (unaligned) |
| 116 | Group | 596-612 | ParentNode, Distance, Anchor, Color, NodeType |

`ChrSpecs.dbc` (65 dwords): 0 ID, 1 class token, 2 spec token, 3 icon, 4-7 Cloth/Leather/Mail/Plate, 8-10
primary stats, 11-16 MeleeDPS/RangedDPS/CasterDPS/Tank/Healer/Support, 17 difficulty, 18 primary resource,
19-23 secondary resources, 24-26 example spells, 27 passive spell, 28 passive entry, 29 Name, 46
Description, 63 SortOrder, 64 role.

## Compatibility layer (step 3)

`client/CoACompat/` (our own Lua; CoA's files are never committed) gives CoA's talent window the built-ins
of CoA's client DLL. It loads in FrameXML after the talent data and before CoA's SharedXML, in the order of
`CoACompat.files`.

- `CoACompat_Core.lua`: custom events and the transport. `RegisterEvent` and its relatives are wrapped in
  every widget type's method table: the window's events (`CHARACTER_ADVANCEMENT_*`,
  `ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED`, `ASCENSION_KNOWN_ENTRIES_UPDATED`, `BUILD_CREATOR_*`,
  ...) are kept in the layer and fired with `CoACompat.Fire`; stock events go to the client.
  `GLOBAL_MOUSE_DOWN/UP` (later clients' events) are made from `IsMouseButtonDown`. Server messages arrive
  as `CHAT_MSG_ADDON` with the prefix `COA1` and are put back together from their parts; uploads leave as
  `u` parts of 200 hex digits. The client asks for the state (`q`) on every `PLAYER_ENTERING_WORLD`.
- `CoACompat_CharacterAdvancement.lua`: `C_CharacterAdvancement` (all 75 functions the window calls) and
  `C_ClassInfo` over `COA_TALENT_DATA`. The known entries, the active slot and the reset credits come from
  the server; the pending build (unsaved changes) lives in the layer. Its checks are the server's: budget
  (the essence row at or below the level), AE for class-tree entries and TE for spec entries, max rank,
  level, all required entries, tab investment (`InvestedBelowThreshold`), one free choice per group.
  Saving uploads every paid or free-choice entry with a rank; the server checks again and answers with the
  known entries (`K`) and the result (`U`). The active spec is the spec whose identity entry
  (`ChrSpecs` PassiveID) is known; switching uploads the class tree and the new spec's identity entry.
  `GetAllEntries` hands out copies, as CoA's data file changes the tables it gets.
- `CoACompat_Stubs.lua`: the other built-ins. Real equivalents for spell knowledge (`IsSpellIDKnown`, from
  the spellbook), spell descriptions and passives (a hidden tooltip), item info, reset credits; empty
  answers for systems FTA does not have (build creator, Mystic Enchants, mythic+, Wildcard, ...). Unknown
  `C_*` namespaces answer `nil` to any call. Nothing replaces a function the client already has.
- `CoACompat_Strings.lua`: English stand-ins for the strings CoA's client loads from its own tables, the
  reason strings, `SPEC_SWAP_SPELLS` (the server's slot spells) and `COA_AUTO_SHOW_TALENTS_LEVEL`.

Not on FTA: stored loadouts, build import/export, the build creator, entry swaps, spell tags; unlearn prices
are charged by the server but not shown before saving.

Test: `lua5.1 client/CoACompat/tests/test_compat.lua` (a mock client API, synthetic data, simulated server
messages; checks the checks, the uploads byte for byte, events and stubs). Not yet run in the client.

## The window (step 4, `tools/ui-port/uipatch.py`)

    python uipatch.py <CoA client> <FTA client> <talent data folder> <out.mpq> [report folder]

Builds `patch-O.mpq` from the CoA client on the PC (nothing of CoA's is kept in this repository):

- **Files**: the closure `uideps.walk` finds from the window's two addons (`Descension_TalentUI`,
  `Descension_CoATalents`), without `GlobalOverwrites.lua`, `SharedOverwrites.lua` and `ErrorHandler` (they replace stock functions) and without CoA's
  Collections host (the layer's `CoACompat_Host.lua` stands in for it). 107 files, moved under
  `Interface\FrameXML\CoA\` and loaded by `Interface\FrameXML\CoATalents.xml`, which FTA's own
  `FrameXML.toc` (copied, with one line added) loads last.
- **Load order** in `CoATalents.xml`: the talent data, `CoAStrings.lua`, the layer, `Snapshot.lua`, CoA's
  files in CoA's toc/addon order, `Restore.lua`.
- **XML edits**: `function="F"` handlers become `<OnX>F(self, ...)</OnX>` bodies; `mixin=` attributes go
  (the OnLoad mixes them in); includes of files left out are dropped; absolute includes are moved too.
- **Strings**: CoA's DLL loads the window's strings from `DBFilesClient\GlobalStrings.dbc` (column 2 the
  tag, column 3 the enUS text), which FTA's client does not read; the ones the window and layer use and FTA
  lacks (120) become `CoAStrings.lua`.
- **FTA's globals win**: CoA's files redefine 114 of FTA's globals (`UIFrameFade*`, `HybridScrollFrame_*`,
  `EditBox_*`, `CLASS_SORT_ORDER`, `LOCALIZED_CLASS_NAMES_*`, a deflate library, ...). `Snapshot.lua`
  saves FTA's values and `Restore.lua` puts them back after CoA's files load; tables keep CoA's extra
  entries (custom classes), and CoA's copies stay in `CoACompat.CoAGlobals`.
- **Art**: textures the files name, and the atlases they use from `AtlasInfo.lua` (exact names, prefixes of
  8+ letters ending in `-`/`_`, `%s`/`%d` patterns with 6+ fixed letters; of `NineSliceLayouts.lua` only
  the layouts other files name). `AtlasInfo.lua` keeps only those rows. Textures FTA's client already has
  are not copied. 212 files, about 210 MB raw; the MPQ is about 76 MB.
- **Report**: `included.tsv` (every file and why it is in), `atlases.tsv` (atlas, texture, literal, file),
  `missing.tsv` (names nothing defines: 21, all guarded with `if X then`, locals the scanner cannot see,
  or utilities the window does not call).

Install: copy `patch-O.mpq` into the FTA client's `Data` folder. Open with the talent key (N) or
`/coatalents` on a CoA class. Errors: `Logs\FrameXML.log` and the in-game error frame.

Test: `python tools/ui-port/test_uipatch.py`.

### The simulator (`tools/ui-sim/`)

    python simtalents.py <FTA client> <patch-O.mpq> <cache folder> --class PROPHET [--level 60] [--known <spec
                         entry>:1] [--spells <folder with Spell.dbc>] [--script file.lua] [--dump out.txt] [--art]

Loads FTA's real interface files and the patch in a Lua 5.1 interpreter and 3.3.5 widget model written in
Python (`minilua.py`, `uisim.py`; no Lua needed), plays the server's messages, opens the window and lists Lua
errors with tracebacks, missing textures and everything drawn. Run it before every install of patch-O. Clean for
all 21 classes with both views, hovering and clicking every node. It cannot show how the art looks.

What the first in-game test (an empty window) taught:

- One failed file empties the window. An icon row missing from `AtlasInfo.lua` stopped `SharedConstants.lua`, so
  every row stays now and only unused art is left out.
- `uideps.walk` cannot see names used only in strings (templates, mixins) or that Wow.exe also contains (`Item`,
  `Spell`): `EXTRA_ROOTS`. Single names from stock files CoA changed come in through `EXTRACT`.
- `SharedOverwrites.lua` and `ErrorHandler` stay out: they hid the real errors. `CoACompat_Client.lua` logs every
  Lua error to `CoACompatErrorLog` in `WTF\Account\<account>\SavedVariables.lua` (written at logout).
- CoA's client adds `bit.contains`, `GetAllAttributes`, `SetMaskedTexture` and others; the layer has them.
  3.3.5 has no texture masks: icons are cut round with `SetPortraitToTexture`.

What the second in-game test (specs shown, none could be chosen) taught:

- Stock `RestrictedExecution.lua` gives strings a frozen copy of the string library. Functions added to `string`
  later are not found as methods (`value:startswith(...)`) from interface files. CoA's `TypeExtensions\string.lua`
  therefore loads first in `FrameXML.toc` (`toc_with_window`). Without it the layout frames broke, and the spec
  name was drawn over its description.
- A specialization is only granted with its signature talent, a paid class talent (first example spell in
  ChrSpecs.dbc). `SwitchActiveChrSpec` uploads both, and leaves out the old spec's talent, like the server's
  `SpecializationSwitch`. The other free entries need not be uploaded: the server derives them.
- The client's error window raises errors of its own while the interface loads; the layer's error handler does not
  pass those on again.
- The simulator missed all this because it lacked `newproxy` (so `RestrictedExecution.lua` stopped early) and
  accepted every upload. It now has both: check that it reproduces a reported error before fixing it.
