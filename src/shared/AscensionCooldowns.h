/*
 * CoA cooldown and riding helpers. On CoA these live in the core
 * (SpellEffects.cpp and SpellMgr.h).
 */

#ifndef MOD_COA_CLASSES_ASCENSION_COOLDOWNS_H
#define MOD_COA_CLASSES_ASCENSION_COOLDOWNS_H

#include "Define.h"

class Player;

// The core defines it with spell effect 165 (SpellEffects.cpp). A zero delta resets the cooldown.
void ModifyAscensionCooldown(Player* player, uint32 spellId, int32 delta, bool resetCategory);

// CoA mounts take their speed from the rider's riding skill instead of the mount spell.
inline int32 GetRidingGroundMountSpeed(uint16 riding)
{
    if (riding >= 150)
        return 100;
    return riding >= 75 ? 60 : 40;
}

#endif
