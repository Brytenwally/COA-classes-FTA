/*
 * CoA cooldown and riding helpers. On CoA these live in the core
 * (SpellEffects.cpp and SpellMgr.h); FTA keeps them in the module.
 */

#ifndef MOD_COA_CLASSES_ASCENSION_COOLDOWNS_H
#define MOD_COA_CLASSES_ASCENSION_COOLDOWNS_H

#include "Define.h"

class Player;

// Ascension data usually names the first rank of a ranked ability, while the
// cooldown the player sees belongs to the rank they own. A zero delta resets.
void ModifyAscensionCooldown(Player* player, uint32 spellId, int32 delta, bool resetCategory);

// CoA mounts take their speed from the rider's riding skill instead of the mount spell.
inline int32 GetRidingGroundMountSpeed(uint16 riding)
{
    if (riding >= 150)
        return 100;
    return riding >= 75 ? 60 : 40;
}

#endif
