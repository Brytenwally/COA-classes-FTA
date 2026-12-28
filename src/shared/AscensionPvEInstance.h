/*
 * CoA's AscensionPvEInstance.h for FTA: where the classes' PvE-only interrupts work. FTA has no scripted private
 * instances, and no CoA raid maps outside the raids themselves.
 */

#ifndef MOD_COA_CLASSES_ASCENSION_PVE_INSTANCE_H
#define MOD_COA_CLASSES_ASCENSION_PVE_INSTANCE_H

#include "Map.h"
#include "Player.h"
#include "Unit.h"

namespace AscensionPvE
{
inline bool IsPvEInstance(Map const* map)
{
    return map && !map->IsBattlegroundOrArena() && (map->IsNonRaidDungeon() || map->IsRaid());
}

inline bool IsPvEInstanceNpcTarget(Unit const* caster, Unit const* target)
{
    if (!caster || !target || !IsPvEInstance(caster->FindMap()))
        return false;
    return !target->IsPlayer() && !target->IsControlledByPlayer() && !target->GetOwnerGUID().IsPlayer();
}

inline void CapSpellCooldown(Player* player, uint32 spellId, uint32 capMs)
{
    if (!player || !spellId)
        return;
    uint32 const remaining = player->GetSpellCooldownDelay(spellId);
    if (remaining > capMs)
        player->ModifySpellCooldown(spellId, -int32(remaining - capMs));
}
}

#endif
