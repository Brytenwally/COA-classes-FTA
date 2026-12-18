#include "CoAClassMechanics.h"
#include "AscensionBarbarian.h"
#include "AscensionBarbarianScaling.h"
#include "SpellInfo.h"

void ApplyCoAClassSpellChanges(SpellInfo* spellInfo)
{
    if (!spellInfo)
        return;

    ApplyAscensionBarbarianSpellChanges(spellInfo);
}

void HandleCoAClassCast(Spell* spell)
{
    HandleAscensionBarbarianCast(spell);
}

void PrepareCoAClassEffects(Spell* spell)
{
    PrepareAscensionBarbarianScaling(spell);
}

void HandleCoAClassAura(Player* player, std::uint32_t spellId, bool apply)
{
    HandleAscensionBarbarianAura(player, spellId, apply);
}
