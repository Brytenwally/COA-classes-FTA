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

## Layout

- `src/mod_coa_classes_loader.cpp`: module entry point.
- `src/CoAClassCoreScripts.cpp`, `src/CoAClassMechanics.*`: connect the core's hooks to each class.
- `src/engine/`: class rules that CoA keeps in its core (attack power formulas, Defiance). On FTA they
  run from the module through existing hooks, so the core holds no per-class code.
- `src/shared/`: stand-ins for CoA core headers the class code includes.
- `src/classes/<class>/`: the class code, copied from CoA with as few changes as possible.

## Status

- Step 1, done: [map of the core edits CoA classes depend on](docs/core-map/README.md).
- Step 2, in progress:
  - done: class identity in the FTA core (AzerothCore_FTA `89d4d1e`): class IDs 12 to 32 (no Hero), `MAX_CLASSES` = 33,
    stock-class fallbacks for per-class formulas, ammo/armor/shield rules, spell effects 165 to 198;
    random playerbots stay on the stock classes.
  - in progress: the shared class layer in the FTA core, pulled in by what Barbarian needs:
    - script hooks: spell before-effects, calculated target, hit result, successful interrupt, global cooldown;
      block, periodic damage result, aura amount, effect base value; spell mod family mask;
      temporary spell swap notices.
    - spell bookkeeping: per-cast script events, off-hand melee spells (`SPELLVALUE_MELEE_ATTACK_TYPE`),
      weapon damage multiplier, flat bonus after weapon percent, extra power spent.
    - combat: conditional crit, crit damage and armor ignore against targets in a state
      (`ASCENSION_STATE_*` class scripts), aura states 26 (slowed) and 28 (health above 80%),
      the max aura stacks spell mod.
    - spell charges: CoA classes use FTA's own charge system (`spell_charge_cooldowns`, addon display),
      with CoA's restore calls and spell effect 187 on top.
    - temporary spell swaps: a talent or proc can show and cast another spell in place of a learned one.
  - Barbarian: compiles against the FTA core. Still to do: build, data (spells and charges from the
    client DBCs, world DB rows) and an in-game test.
  - Left for the classes that need them: class-specific conditions in the conditional crit system
    (Necromancer, Spirit Mage, Son of Arugal, Knight of Xoroth) and `AscensionInheritsResolvedAmount`.
