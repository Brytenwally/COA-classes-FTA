/*
 * Port of CoA's ModifyAscensionCooldown (CoA SpellEffects.cpp).
 */

#include "AscensionCooldowns.h"
#include "DBCStores.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include "WorldPacket.h"
#include <set>

namespace
{
// Clearing a cooldown also clears the global cooldown sweep on the client's
// action button, so a reset mid global cooldown re-sends what is left of it.
void ResendRemainingGlobalCooldown(Player* player, uint32 spellId)
{
    SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(spellId);
    if (!spellInfo || !player->HasActiveSpell(spellId) || player->HasSpellCooldown(spellId))
        return;

    if (uint32 remaining = player->GetGlobalCooldownMgr().GetGlobalCooldown(spellInfo))
    {
        WorldPacket data;
        player->BuildCooldownPacket(data, SPELL_COOLDOWN_FLAG_NONE, spellId, remaining);
        player->SendDirectMessage(&data);
    }
}

void ResendRemainingGlobalCooldowns(Player* player, uint32 spellId, uint32 category)
{
    std::set<uint32> clearedSpells;
    for (uint32 rankId = sSpellMgr->GetFirstSpellInChain(spellId); rankId;
        rankId = sSpellMgr->GetNextSpellInChain(rankId))
        clearedSpells.insert(rankId);

    clearedSpells.insert(spellId);

    if (category)
    {
        SpellCategoryStore::const_iterator categorySpells = sSpellsByCategoryStore.find(category);
        if (categorySpells != sSpellsByCategoryStore.end())
            for (std::pair<bool, uint32> const& categorySpell : categorySpells->second)
                clearedSpells.insert(categorySpell.second);
    }

    // An instant spell starts its global cooldown only after its own effects
    // ran, so wait for the next update before looking at it.
    ObjectGuid const playerGuid = player->GetGUID();
    player->m_Events.AddEventAtOffset([playerGuid, clearedSpells]()
    {
        Player* target = ObjectAccessor::FindPlayer(playerGuid);
        if (!target)
            return;

        for (uint32 clearedSpellId : clearedSpells)
            ResendRemainingGlobalCooldown(target, clearedSpellId);
    }, 0ms);
}

void ResetAscensionCooldown(Player* player, uint32 spellId, bool resetCategory)
{
    if (!player || !spellId)
        return;

    bool cleared = player->HasSpellCooldown(spellId);
    uint32 category = 0;
    if (resetCategory)
        if (SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(spellId))
            if ((category = spellInfo->GetCategory()))
            {
                SpellCategoryStore::const_iterator categorySpells = sSpellsByCategoryStore.find(category);
                if (categorySpells != sSpellsByCategoryStore.end())
                    for (std::pair<bool, uint32> const& categorySpell : categorySpells->second)
                        cleared = cleared || player->HasSpellCooldown(categorySpell.second);
            }
    if (!cleared)
        return;

    player->RemoveSpellCooldown(spellId, true);
    if (category)
        player->RemoveCategoryCooldown(category);
    ResendRemainingGlobalCooldowns(player, spellId, category);
}

void ModifyAscensionRankCooldown(Player* player, uint32 spellId, int32 delta, bool resetCategory)
{
    if (!delta)
    {
        ResetAscensionCooldown(player, spellId, resetCategory);
        return;
    }

    if (delta < 0)
    {
        uint32 remaining = player->GetSpellCooldownDelay(spellId);
        uint64 reduction = uint64(-int64(delta));
        if (!remaining || reduction >= remaining)
        {
            ResetAscensionCooldown(player, spellId, resetCategory);
            return;
        }
    }

    player->ModifySpellCooldown(spellId, delta);
}
}

void ModifyAscensionCooldown(Player* player, uint32 spellId, int32 delta, bool resetCategory)
{
    if (!player || !spellId)
        return;

    for (uint32 rankId = sSpellMgr->GetFirstSpellInChain(spellId); rankId;
        rankId = sSpellMgr->GetNextSpellInChain(rankId))
        if (rankId == spellId || player->GetSpellCooldownDelay(rankId))
            ModifyAscensionRankCooldown(player, rankId, delta, resetCategory);
}
