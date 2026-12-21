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
