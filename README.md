# COA-classes-FTA

Conquest of Azeroth (CoA) classes for the From The Ashes (FTA) AzerothCore core: the 21 CoA classes (IDs 12 to 32).
CoA's classless Hero (ID 10) is not part of FTA.

The classes come from [azerothcore-wotlk-coa](https://github.com/Brytenwally/azerothcore-wotlk-coa), which is
read-only for this project. Core changes they need go into
[AzerothCore_FTA](https://github.com/Brytenwally/AzerothCore_FTA); the class code lives here.

## Status

- Step 1, done: [map of the core edits CoA classes depend on](docs/core-map/README.md).
- Step 2, in progress:
  - done: class identity in the FTA core (AzerothCore_FTA `89d4d1e`): class IDs 12 to 32 (no Hero), `MAX_CLASSES` = 33,
    stock-class fallbacks for per-class formulas, ammo/armor/shield rules, spell effects 165 to 198 (no handlers yet);
    random playerbots stay on the stock classes.
  - next: the shared CoA class layer and its hooks, then Barbarian end to end.
