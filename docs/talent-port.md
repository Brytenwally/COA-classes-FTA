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
| client to server | `COA1 i guidhex`: inspect | (CoA's inspect request) |

The state is sent on the first update in the world after login, and whenever the client sends `q`.
Switching the specialization is an upload with the new spec's entries, as on CoA.
