#ifndef COA_CLASS_MECHANICS_H
#define COA_CLASS_MECHANICS_H

#include <cstdint>

class Player;
class Spell;
class SpellInfo;

// One entry point per core event; each forwards to the classes ported so far.
// Ported from CoA's AscensionClassMechanics (azerothcore-wotlk-coa src/server/coa).
void ApplyCoAClassSpellChanges(SpellInfo* spellInfo);
void HandleCoAClassCast(Spell* spell);
void PrepareCoAClassEffects(Spell* spell);
void HandleCoAClassAura(Player* player, std::uint32_t spellId, bool apply);

#endif
