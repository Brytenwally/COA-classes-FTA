# COA-classes-FTA

Conquest of Azeroth (CoA) classes for the From The Ashes (FTA) AzerothCore core: the 21 CoA classes (IDs 12 to 32).
CoA's classless Hero (ID 10) is not part of FTA.

The classes come from [azerothcore-wotlk-coa](https://github.com/Brytenwally/azerothcore-wotlk-coa), which is
read-only for this project. Core changes they need go into
[AzerothCore_FTA](https://github.com/Brytenwally/AzerothCore_FTA); the class code lives here.

## Install

This repository is an AzerothCore module named `mod-coa-classes`. Put it in the core's `modules/` folder as
`modules/mod-coa-classes` and re-run CMake. [FTA-Build](https://github.com/Brytenwally/FTA-Build) does this
in CI. Copy `conf/mod_coa_classes.conf.dist` to `mod_coa_classes.conf`. `CoAClasses.Enable = 0` turns every
class script off.

### Into an existing repack

`tools/installer/` adds everything to a From The Ashes repack that is already set up, and can undo it.

- `make-package.bat` (for the maintainer) builds the package: the server binaries from the latest
  [FTA-Build](https://github.com/Brytenwally/FTA-Build/releases) release (or a zip you pick), the merged DBCs,
  the world SQL and the client patches from a `dbc-merge` output folder.
- `install.bat` (shipped in the package) asks for the server and client folders and installs. It backs up
  every file it replaces, dumps the world tables it changes, never replaces a `.conf` (missing options are
  appended between marked lines) and makes `Wow-CoA.exe` from the user's own `Wow.exe`. Run it again and
  pick Revert to restore the backup.

## Layout

- `src/mod_coa_classes_loader.cpp`: module entry point.
- `src/CoAClassCoreScripts.cpp`: connects the core's hooks to the class dispatcher and the resource service.
- `src/engine/`: class rules CoA keeps in its core: the class resource service (CoA `AscensionCompat.cpp`),
  Defiance, and placeholders for the unported talent service.
- `src/shared/`: CoA's class dispatcher (`AscensionClassMechanics*`), shared helpers copied from CoA
  (smart heal, conditional combat, client DBC reader, ...) and stand-ins for CoA core headers.
- `src/classes/<class>/`: the class code, copied from CoA with as few changes as possible.
- `tools/installer/`: the repack installer and its package builder.
- `tools/dbc-merge/`: merges CoA's server DBCs into FTA's (Python; runs where the game data is).

## Status

- Step 1, done: [map of the core edits CoA classes depend on](docs/core-map/README.md).
- [Client data (DBC) the classes need](docs/client-data.md). The server DBCs are merged (FTA IDs first; 2,659
  CoA spells moved to new IDs, and the module code follows them): see section 5 there.
- Step 2, done: class identity in the FTA core (class IDs 12 to 32, no Hero, `MAX_CLASSES` = 33).
- Step 3, in progress: all 21 classes are in `src/classes/` and compile against the FTA core. The FTA core has the
  CoA APIs they call: script values on spells and auras, spell mod ops 32 to 46, CoA aura types 317 to 365,
  the spell charge bridge (CoA `MaxCharges` / `ChargeRecoveryTime` become FTA charge pools), attack power and
  spell power coefficient mods, the CoA unit, spell and player script hooks, and the CoA melee attack power
  formulas.

Nothing has been tested in game yet. The classes also need the merged DBCs in the client (MPQ patch) and their
world DB rows.

### Not ported yet

These CoA core behaviours are declared in the FTA core (so the class code compiles) or are missing, but
do not act yet:

- The talent, specialization and class spell learning system (CoA `AscensionClassService`). It is tied to
  CoA's client protocol. `SynchronizeAscensionTalentReplacements` is a stub that does nothing.
- About 140 class checks inside CoA's core files (Unit, Player, Spell, SpellEffects, SpellInfo,
  SpellAuraEffects, StatSystem, Pet, TemporarySummon, CreatureAISelector, MiscHandler), for example spells
  castable while moving (`CanCastSpellWhileMoving`), the form landing grace, Necromancer and Witch Hunter
  power pools on power effects.
- The core code that reads the CoA aura types 317 to 365 (about 41 places). Five have handlers:
  stat from stat, max mana from stat, hit chance, crit chance, flat attack power.
- Where the core reads the new spell mod ops: max targets, jump distance, school override,
  crit healing bonus, healing coefficient mods.
- Most new `SpellInfo` fields are only declared (for example `AscensionIgnoreAbsorb`,
  `IgnoreSpellLevelPenalty`, `AscensionBattlegroundCatchUpSkip`).
- Spell mod families 31 to 35 and `SpellAffect.dbc` targets.
- `Spell::SetJumpFinalOrientation` stores the facing; FTA's jump does not use it.
- CoA's battleground bracket scaling: FTA has none, so those helpers return the unscaled values.
- Raid encounter kill credit (used by Sun Cleric's boss check): FTA has no such store.
