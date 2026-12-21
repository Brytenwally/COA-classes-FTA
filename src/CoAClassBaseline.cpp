// Starting spells, skills, weapon and armor proficiencies, languages and gear of the CoA classes.
// Ported from CoA's AscensionClassService (azerothcore-wotlk-coa src/server/coa/AscensionCompat.cpp:
// InitializeLiveBaseline, InitializeLiveStarterKit, SynchronizeProficiencies and the racial helpers).
//
// FTA's playercreateinfo_skills rows only cover FTA's own classes, so on FTA these are the only source
// of a CoA class's languages, weapon skills and armor proficiencies, as on CoA.
//
// Differences from CoA:
// - A missing spell, skill line or item does not refuse the character. It is left out and logged.
// - The starter gear is only placed when every item of the class exists. Until then the core's stock
//   outfit is used, and the gear follows on a later login, once the items are in the database.
// - Characters created before this existed get the baseline and the gear on their next login.

#include "AscensionFelsworn.h"
#include "AscensionRacialAbilities.h"
#include "AscensionStarcaller.h"
#include "AscensionStarterData.h"
#include "CoAClassesConfig.h"
#include "DBCStores.h"
#include "Item.h"
#include "Log.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "ScriptMgr.h"
#include "SpellMgr.h"
#include <algorithm>
#include <unordered_set>
#include <vector>

namespace
{
// Player setting sources. A value below the revision means the step still has to run.
char const* const BaselineSetting = "coa.class_baseline";
char const* const StarterSetting = "coa.class_starter";
constexpr uint32 BaselineRevision = 1;
constexpr uint32 StarterRevision = 1;

bool Applies(Player const* player)
{
    return CoAClassesConfig::Enabled() && IsAscensionClass(player->getClass());
}

std::vector<uint32> RacialSpells(Player const* player)
{
    std::vector<uint32> spells;
    for (auto const& skill : AscensionRacialAbilities::Skills)
        if (skill.RaceId == player->getRace())
            for (SkillLineAbilityEntry const* ability : GetSkillLineAbilitiesBySkillLine(skill.SkillId))
                if (AscensionRacialAbilities::CanLearn(*ability, player->getRace(), player->getClass()))
                    spells.push_back(ability->Spell);

    std::sort(spells.begin(), spells.end());
    spells.erase(std::unique(spells.begin(), spells.end()), spells.end());
    return spells;
}

bool CanGrantRacialSpell(Player const* player, uint32 spellId)
{
    if (!AscensionFelsworn::CanLearnRift(player, spellId) || !AscensionStarcaller::CanLearnMount(player, spellId))
        return false;

    bool racial = false;
    auto const bounds = sSpellMgr->GetSkillLineAbilityMapBounds(spellId);
    for (auto itr = bounds.first; itr != bounds.second; ++itr)
        if (AscensionRacialAbilities::GetRace(itr->second->SkillLine))
        {
            racial = true;
            if (AscensionRacialAbilities::CanLearn(*itr->second, player->getRace(), player->getClass()))
                return true;
        }
    return !racial;
}

bool ScalesWithLevel(uint16 skillId)
{
    return std::any_of(AscensionCompatData::ProficiencyDefinitions.begin(),
        AscensionCompatData::ProficiencyDefinitions.end(), [skillId](auto const& definition)
        { return definition.SkillId == skillId && definition.ScalesWithLevel; });
}

// Before the first save (creation) spells are added silently; in the world they are learned so the
// client is told.
void Grant(Player* player, uint32 spellId, bool inWorld)
{
    if (player->HasSpell(spellId))
        return;
    if (!sSpellMgr->GetSpellInfo(spellId))
    {
        LOG_ERROR("module", "mod-coa-classes: starting spell {} of class {} does not exist", spellId, uint32(player->getClass()));
        return;
    }
    if (inWorld)
        player->learnSpell(spellId, false);
    else
        player->addSpell(spellId, SPEC_MASK_ALL, true);
}

// A language is spoken through its spell (Language: Common is 668), which the core teaches with the
// skill only where SkillLineAbility.dbc allows the race and class. FTA's rows there only cover FTA's own
// classes, so a CoA class gets the skill without the spell. Every language skill the character has
// gets its spell here.
void GrantLanguageSpells(Player* player, bool inWorld)
{
    for (LanguageDesc const& language : lang_description)
        if (language.spell_id && language.skill_id && player->HasSkill(language.skill_id))
            Grant(player, language.spell_id, inWorld);
}

void ApplyBaseline(Player* player, bool inWorld)
{
    uint8 const classId = player->getClass();

    for (uint32 spellId : RacialSpells(player))
        Grant(player, spellId, inWorld);

    for (auto const& entry : AscensionLiveBaseline::Spells)
    {
        if (entry.ClassId != classId || (entry.RaceId && entry.RaceId != player->getRace()))
            continue;
        if (!CanGrantRacialSpell(player, entry.SpellId))
        {
            if (player->HasSpell(entry.SpellId))
                player->removeSpell(entry.SpellId, SPEC_MASK_ALL, false);
            continue;
        }
        Grant(player, entry.SpellId, inWorld);
    }

    for (auto const& entry : AscensionLiveBaseline::Proficiencies)
        if (entry.ClassId == classId)
            Grant(player, entry.SpellId, inWorld);

    for (auto const& entry : AscensionLiveBaseline::Skills)
    {
        if (entry.ClassId != classId)
            continue;
        if (!sSkillLineStore.LookupEntry(entry.SkillId))
        {
            LOG_ERROR("module", "mod-coa-classes: starting skill line {} of class {} does not exist", entry.SkillId, uint32(classId));
            continue;
        }
        bool const scales = ScalesWithLevel(entry.SkillId) || entry.SkillId == SKILL_UNARMED;
        uint16 const maximum = scales ? player->GetMaxSkillValueForLevel() : entry.Maximum;
        uint16 const value = scales ? maximum : entry.Rank;
        if (player->HasSkill(entry.SkillId))
        {
            // Never lower a skill the character already raised.
            if (player->GetPureSkillValue(entry.SkillId) >= value && player->GetPureMaxSkillValue(entry.SkillId) >= maximum)
                continue;
            player->SetSkill(entry.SkillId, player->GetSkillStep(entry.SkillId),
                std::max(value, player->GetPureSkillValue(entry.SkillId)), std::max(maximum, player->GetPureMaxSkillValue(entry.SkillId)));
            continue;
        }
        player->SetSkill(entry.SkillId, 0, value, maximum);
    }

    GrantLanguageSpells(player, inWorld);
}

// Keeps the weapon and armor proficiencies in step with the class, its talents and the level.
void SynchronizeProficiencies(Player* player)
{
    uint8 const classId = player->getClass();
    auto allowed = [player, classId](uint32 proficiencySpellId)
    {
        for (auto const& entry : AscensionLiveBaseline::Proficiencies)
            if (entry.ClassId == classId && entry.SpellId == proficiencySpellId)
                return true;
        for (auto const& entry : AscensionCompatData::TalentProficiencies)
            if (entry.ClassId == classId && entry.ProficiencySpellId == proficiencySpellId && player->HasSpell(entry.TalentSpellId))
                return true;
        return false;
    };

    for (auto const& definition : AscensionCompatData::ProficiencyDefinitions)
    {
        if (allowed(definition.SpellId))
        {
            if (!player->HasSpell(definition.SpellId) && sSpellMgr->GetSpellInfo(definition.SpellId))
                player->learnSpell(definition.SpellId, false);

            uint16 const maximum = definition.ScalesWithLevel ? player->GetMaxSkillValueForLevel() : 1;
            uint16 const step = player->HasSkill(definition.SkillId) ? player->GetSkillStep(definition.SkillId) : 0;
            player->SetSkill(definition.SkillId, step, maximum, maximum);
            continue;
        }

        if (player->HasSpell(definition.SpellId))
            player->removeSpell(definition.SpellId, SPEC_MASK_ALL, false);
        if (player->HasSkill(definition.SkillId))
            player->SetSkill(definition.SkillId, 0, 0, 0);
    }

    for (uint16 skill : { uint16(SKILL_DEFENSE), uint16(SKILL_UNARMED) })
        if (player->HasSkill(skill))
        {
            uint16 const maximum = player->GetMaxSkillValueForLevel();
            player->SetSkill(skill, player->GetSkillStep(skill), maximum, maximum);
            if (skill == SKILL_DEFENSE)
                player->UpdateDefenseBonusesMod();
        }
}

bool StarterItemsExist(uint8 classId)
{
    bool any = false;
    for (auto const& entry : AscensionCompatData::LiveStarterItems)
    {
        if (entry.ClassId != classId)
            continue;
        any = true;
        if (!sObjectMgr->GetItemTemplate(entry.ItemId))
            return false;
    }
    return any;
}

// At creation: every item in its exact CoA slot, or nothing (the core's stock outfit is used instead).
bool PlaceStarterKit(Player* player)
{
    uint8 const classId = player->getClass();
    if (!StarterItemsExist(classId))
    {
        LOG_INFO("module", "mod-coa-classes: starter items of class {} are not all in item_template; using the stock outfit", uint32(classId));
        return false;
    }

    std::unordered_set<uint16> positions;
    for (auto const& entry : AscensionCompatData::LiveStarterItems)
    {
        if (entry.ClassId != classId)
            continue;

        ItemTemplate const* item = sObjectMgr->GetItemTemplate(entry.ItemId);
        bool const equipped = entry.Slot < EQUIPMENT_SLOT_END;
        uint16 const position = uint16(entry.Bag) << 8 | entry.Slot;
        if (entry.Bag != INVENTORY_SLOT_BAG_0 || !entry.Count || entry.Count > item->GetMaxStackSize() ||
            (equipped && entry.Count != 1) || (!equipped && (entry.Slot < INVENTORY_SLOT_ITEM_START || entry.Slot >= INVENTORY_SLOT_ITEM_END)) ||
            !positions.insert(position).second)
            return false;

        if (equipped)
        {
            uint16 destination = 0;
            if (player->CanEquipNewItem(entry.Slot, destination, entry.ItemId, false) != EQUIP_ERR_OK || destination != position)
                return false;
        }
        else
        {
            ItemPosCountVec destinations;
            if (player->CanStoreNewItem(entry.Bag, entry.Slot, destinations, entry.ItemId, entry.Count) != EQUIP_ERR_OK ||
                destinations.size() != 1 || destinations.front().pos != position)
                return false;
        }
    }

    for (auto const& entry : AscensionCompatData::LiveStarterItems)
    {
        if (entry.ClassId != classId)
            continue;

        uint16 const position = uint16(entry.Bag) << 8 | entry.Slot;
        if (entry.Slot < EQUIPMENT_SLOT_END)
        {
            uint16 destination = 0;
            if (player->CanEquipNewItem(entry.Slot, destination, entry.ItemId, false) == EQUIP_ERR_OK && destination == position)
                player->EquipNewItem(destination, entry.ItemId, false);
        }
        else
        {
            ItemPosCountVec destinations;
            if (player->CanStoreNewItem(entry.Bag, entry.Slot, destinations, entry.ItemId, entry.Count) == EQUIP_ERR_OK)
                player->StoreNewItem(destinations, entry.ItemId, true);
        }
    }
    return true;
}

// For characters made before the items existed: whatever they lack, in the best free slot.
bool RestoreStarterKit(Player* player)
{
    uint8 const classId = player->getClass();
    if (!StarterItemsExist(classId))
        return false;

    uint32 restored = 0;
    for (auto const& entry : AscensionCompatData::LiveStarterItems)
    {
        if (entry.ClassId != classId || player->HasItemCount(entry.ItemId, 1, true))
            continue;

        bool placed = false;
        if (entry.Slot < EQUIPMENT_SLOT_END && !player->GetItemByPos(INVENTORY_SLOT_BAG_0, entry.Slot))
        {
            uint16 destination = 0;
            if (player->CanEquipNewItem(entry.Slot, destination, entry.ItemId, false) == EQUIP_ERR_OK)
                placed = player->EquipNewItem(destination, entry.ItemId, true) != nullptr;
        }
        if (!placed)
        {
            ItemPosCountVec destinations;
            if (player->CanStoreNewItem(NULL_BAG, NULL_SLOT, destinations, entry.ItemId, entry.Count) == EQUIP_ERR_OK)
                placed = player->StoreNewItem(destinations, entry.ItemId, true) != nullptr;
        }
        if (placed)
            ++restored;
        else
            LOG_ERROR("module", "mod-coa-classes: no room for starter item {} of {}", entry.ItemId, player->GetName());
    }
    if (restored)
        LOG_INFO("module", "mod-coa-classes: gave {} starter items to {}", restored, player->GetName());
    return true;
}
}

class CoAClassBaselinePlayerScript : public PlayerScript
{
public:
    CoAClassBaselinePlayerScript()
        : PlayerScript("CoAClassBaselinePlayerScript", { PLAYERHOOK_ON_CREATE_INITIAL_ITEMS, PLAYERHOOK_ON_LOGIN, PLAYERHOOK_ON_LEVEL_CHANGED }) { }

    bool OnPlayerCreateInitialItems(Player* player, bool& handled) override
    {
        if (handled || !Applies(player))
            return true;

        ApplyBaseline(player, false);
        if (PlaceStarterKit(player))
            handled = true;
        return true;
    }

    // The settings are stored with the character after creation: the first login marks what creation did.
    void OnPlayerLogin(Player* player) override
    {
        if (!Applies(player))
            return;

        if (player->GetPlayerSetting(BaselineSetting, 0).value < BaselineRevision)
        {
            ApplyBaseline(player, true);
            player->UpdatePlayerSetting(BaselineSetting, 0, BaselineRevision);
        }
        SynchronizeProficiencies(player);
        GrantLanguageSpells(player, true);

        if (player->GetPlayerSetting(StarterSetting, 0).value < StarterRevision && RestoreStarterKit(player))
            player->UpdatePlayerSetting(StarterSetting, 0, StarterRevision);
    }

    void OnPlayerLevelChanged(Player* player, uint8 /*oldLevel*/) override
    {
        if (Applies(player))
            SynchronizeProficiencies(player);
    }
};

void AddCoAClassBaseline()
{
    new CoAClassBaselinePlayerScript();
}
