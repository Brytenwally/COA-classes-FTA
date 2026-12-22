// Class resources (Static, Heat and Embers, Souls, Blood Thirst and the rest),
// kept as aura stacks on the player.
// Ported from AscensionResourceService in CoA's AscensionCompat.cpp
// (azerothcore-wotlk-coa src/server/coa), lines 4239-5165, unchanged apart
// from the FTA notes below.

#include "AscensionResourceService.h"
#include "AscensionCustomResourceData.h"
#include "AscensionPrimalistEarthshaping.h"
#include "AscensionReaperTalents.h"
#include "AscensionCultist.h"
#include "AscensionFelsworn.h"
#include "AscensionPyromancer.h"
#include "AscensionSunCleric.h"
#include "AscensionTinker.h"
#include "AscensionVenomancer.h"
#include "Chat.h"
#include "Log.h"
#include "ObjectGuid.h"
#include "Player.h"
#include "Spell.h"
#include "SpellAuraEffects.h"
#include "SpellAuras.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include <algorithm>
#include <array>
#include <unordered_map>
#include <unordered_set>
#include <utility>

namespace
{
constexpr uint32 SPELL_PYROMANCER_HEAT = 807389;
constexpr uint32 SPELL_PYROMANCER_EMBER = 807533;
constexpr uint32 SPELL_PRIMALIST_EARTHSHAPING = 680441;
constexpr uint32 SPELL_STORMBRINGER_STATIC = 803102;
constexpr uint32 SPELL_STORMBRINGER_CHARGED_CONDUIT = 803790;
constexpr uint32 SPELL_STORMBRINGER_WRATH_OF_ALAKIR = 300834;
constexpr uint32 SPELL_STORMBRINGER_UNSHACKLE_EXTENSION = 300835;
constexpr uint32 SPELL_BLOODMAGE_THIRST_PASSIVE = 92112;
constexpr uint32 SPELL_BLOODMAGE_THIRST = 706613;
constexpr uint32 SPELL_REAPER_REAPED_SOUL = 691807;
constexpr uint32 SPELL_REAPER_SOUL_INFUSION = 803031;
constexpr uint32 SPELL_REAPER_SOUL_INFUSION_REMOVER = 561290;
constexpr uint32 SPELL_REAPER_SOUL_FRAGMENT = 805077;
constexpr uint32 SPELL_REAPER_GENERATE_SOUL = 805078;
constexpr uint32 SPELL_REAPER_SCYTHE_RUSH = 691803;
constexpr uint32 SPELL_REAPER_SCYTHE_RUSH_MARKER = 691816;
constexpr uint32 SPELL_REAPER_HARVEST_TIME = 803995;

constexpr uint8 PYROMANCER_HEAT_PER_EMBER = 100;
constexpr uint8 REAPER_SOUL_FRAGMENT_COST = 3;

constexpr std::array<uint32, 12> REAPER_ALL_SOUL_CONSUMERS =
{{
    691898,
    691899,
    691989,
    692044,
    572341, 572342, 573316, 573317, 573318, 573319, 573321, 573322
}};

constexpr std::array<std::pair<uint32, uint32>, 1> REAPER_ONE_SOUL_CONSUMERS =
{{
    {691805, 691805}
}};

}

// Outside the anonymous namespace: CoAClassService.cpp uses it too.
bool IsAscensionCustomClass(Player const* player)
{
    uint8 playerClass = player->getClass();
    return playerClass >= CLASS_BARBARIAN && playerClass <= CLASS_SPIRIT_MAGE;
}

namespace
{
class AscensionResourceService
{
public:
    static AscensionResourceService& Instance()
    {
        static AscensionResourceService instance;
        return instance;
    }

    void ValidateDefinitions() const
    {
        std::unordered_set<uint32> checkedResourceSpells;
        uint32 missingResourceSpells = 0;
        uint32 missingAbilitySpells = 0;

        auto validateResourceSpell =
            [&checkedResourceSpells, &missingResourceSpells](uint32 spellId)
            {
                if (!spellId || !checkedResourceSpells.insert(spellId).second)
                    return;

                if (!sSpellMgr->GetSpellInfo(spellId))
                {
                    LOG_ERROR("coa",
                        "Ascension resource spell {} is missing from the server DBC",
                        spellId);
                    ++missingResourceSpells;
                }
            };

        for (AscensionCompatData::ResourceDisplay const& display :
             AscensionCompatData::ResourceDisplays)
            validateResourceSpell(display.SpellId);

        for (AscensionCompatData::ResourceThresholdRule const& rule :
             AscensionCompatData::ResourceThresholdRules)
        {
            validateResourceSpell(rule.ResourceSpellId);
            validateResourceSpell(rule.ThresholdSpellId);
        }

        validateResourceSpell(SPELL_REAPER_GENERATE_SOUL);
        validateResourceSpell(SPELL_BLOODMAGE_THIRST_PASSIVE);

        for (AscensionCompatData::ResourceGainRule const& rule :
             AscensionCompatData::ResourceGainRules)
        {
            validateResourceSpell(rule.ResourceSpellId);
            validateResourceSpell(rule.RequiredAuraSpellId);
            validateResourceSpell(rule.ForbiddenAuraSpellId);
            if (rule.ChancePercent > 100)
            {
                LOG_ERROR("coa",
                    "Ascension resource generator {}-{} has invalid chance {}",
                    rule.FirstSpellId, rule.LastSpellId,
                    uint32(rule.ChancePercent));
                ++missingResourceSpells;
            }

            if (!rule.FirstSpellId && !rule.LastSpellId)
                continue;

            for (uint32 spellId = rule.FirstSpellId;
                 spellId <= rule.LastSpellId; ++spellId)
            {
                if (!sSpellMgr->GetSpellInfo(spellId))
                {
                    LOG_ERROR("coa",
                        "Ascension resource generator spell {} is missing from the server DBC",
                        spellId);
                    ++missingAbilitySpells;
                }
            }
        }

        for (AscensionCompatData::NativePowerGainRule const& rule :
             AscensionCompatData::NativePowerGainRules)
        {
            validateResourceSpell(rule.RequiredAuraSpellId);
            validateResourceSpell(rule.ForbiddenAuraSpellId);
            validateResourceSpell(rule.AmountSpellId);
            if (rule.PowerType >= MAX_POWERS)
            {
                LOG_ERROR("coa",
                    "Ascension native resource generator has invalid power type {}",
                    uint32(rule.PowerType));
                ++missingResourceSpells;
            }

            if (!rule.FirstSpellId && !rule.LastSpellId)
                continue;

            for (uint32 spellId = rule.FirstSpellId;
                 spellId <= rule.LastSpellId; ++spellId)
            {
                if (!sSpellMgr->GetSpellInfo(spellId))
                {
                    LOG_ERROR("coa",
                        "Ascension native resource generator spell {} is missing from the server DBC",
                        spellId);
                    ++missingAbilitySpells;
                }
            }
        }

        for (AscensionCompatData::ResourceCostRule const& rule :
             AscensionCompatData::ResourceCostRules)
        {
            validateResourceSpell(rule.ResourceSpellId);
            validateResourceSpell(rule.PreserveCostAuraSpellId);
            if (rule.PreserveCostChancePercent > 100)
            {
                LOG_ERROR("coa",
                    "Ascension resource spender {}-{} has invalid preserve-cost chance {}",
                    rule.FirstSpellId, rule.LastSpellId,
                    uint32(rule.PreserveCostChancePercent));
                ++missingResourceSpells;
            }
            for (uint32 spellId = rule.FirstSpellId;
                 spellId <= rule.LastSpellId; ++spellId)
            {
                if (!sSpellMgr->GetSpellInfo(spellId))
                {
                    LOG_ERROR("coa",
                        "Ascension resource spender spell {} is missing from the server DBC",
                        spellId);
                    ++missingAbilitySpells;
                }
            }
        }

        for (uint32 spellId : REAPER_ALL_SOUL_CONSUMERS)
        {
            if (!sSpellMgr->GetSpellInfo(spellId))
            {
                LOG_ERROR("coa",
                    "Ascension Reaper all-soul consumer spell {} is missing from the server DBC",
                    spellId);
                ++missingAbilitySpells;
            }
        }

        for (std::pair<uint32, uint32> const& range :
             REAPER_ONE_SOUL_CONSUMERS)
        {
            for (uint32 spellId = range.first; spellId <= range.second;
                 ++spellId)
            {
                if (!sSpellMgr->GetSpellInfo(spellId))
                {
                    LOG_ERROR("coa",
                        "Ascension Reaper one-soul consumer spell {} is missing from the server DBC",
                        spellId);
                    ++missingAbilitySpells;
                }
            }
        }

        LOG_INFO("coa",
            "Validated {} custom resource auras and spell helpers; {} resource spells and {} mapped abilities are missing",
            checkedResourceSpells.size(), missingResourceSpells,
            missingAbilitySpells);
    }

    void OnPlayerLogin(Player* player) const
    {
        ForgetStaticDecay(player->GetGUID());
        if (IsAscensionCustomClass(player))
            SynchronizeThresholdResources(player);
    }

    void OnPlayerUpdate(Player* player, uint32 diff) const
    {
        if (IsAscensionCustomClass(player))
        {
            DecayStatic(player, diff);
            SynchronizeThresholdResources(player);
        }
    }

    void OnPlayerLogout(Player* player) const
    {
        if (player)
            ForgetStaticDecay(player->GetGUID());
    }

    [[nodiscard]] bool CanPrepare(Spell* spell) const
    {
        if (!spell)
            return true;

        Player* player = spell->GetCaster()->ToPlayer();
        if (!player)
            return true;

        if (spell->GetSpellInfo()->Id != SPELL_REAPER_GENERATE_SOUL ||
            player->getClass() != CLASS_REAPER)
            return true;

        return GetAuraStacks(player, SPELL_REAPER_SOUL_FRAGMENT) >=
               REAPER_SOUL_FRAGMENT_COST;
    }

    void CheckCast(Spell* spell, SpellCastResult& result) const
    {
        if (!spell || result != SPELL_CAST_OK)
            return;

        Player* player = spell->GetCaster()->ToPlayer();
        if (!player || (spell->IsTriggered() && !IsStormbringerCastWhileCasting(player, spell)))
            return;

        SpellInfo const* spellInfo = spell->GetSpellInfo();
        uint32 spellId = spellInfo->Id;
        if (player->getClass() == CLASS_RANGER &&
            spellInfo->SpellFamilyName == uint32(CLASS_RANGER) + 6 &&
            spellInfo->CasterAuraSpell == 804329 && !player->HasAura(804329))
        {
            result = SPELL_FAILED_CASTER_AURASTATE;
            return;
        }

        if (player->getClass() == CLASS_REAPER && spellId == SPELL_REAPER_SCYTHE_RUSH)
        {
            Unit* target = spell->m_targets.GetUnitTarget();
            if (target && target->HasAura(SPELL_REAPER_SCYTHE_RUSH_MARKER,
                    player->GetGUID()))
            {
                result = SPELL_FAILED_TARGET_AURASTATE;
                return;
            }
        }

        for (AscensionCompatData::ResourceCostRule const& rule :
             AscensionCompatData::ResourceCostRules)
        {
            if (!Matches(player, spellId, rule.ClassId, rule.FirstSpellId,
                    rule.LastSpellId))
                continue;

            if (GetAuraStacks(player, rule.ResourceSpellId) < rule.Amount)
                result = SPELL_FAILED_NO_POWER;
            return;
        }
    }

    static bool IsStormbringerCastWhileCasting(Player const* player, Spell const* spell)
    {
        constexpr uint32 castWhileCastingFlags = TRIGGERED_IGNORE_CAST_IN_PROGRESS | TRIGGERED_CAST_DIRECTLY;
        return player->getClass() == CLASS_STORMBRINGER &&
            spell->GetSpellInfo()->HasAttribute(SPELL_ATTR4_ALLOW_CAST_WHILE_CASTING) &&
            !(uint32(spell->GetTriggeredCastFlags()) & TRIGGERED_FULL_MASK & ~castWhileCastingFlags);
    }

    void OnSpellCast(Spell* spell) const
    {
        if (!spell)
            return;

        Player* player = spell->GetCaster()->ToPlayer();
        if (!player || !IsAscensionCustomClass(player) ||
            (spell->IsTriggered() && !IsStormbringerCastWhileCasting(player, spell)))
            return;

        SpellInfo const* spellInfo = spell->GetSpellInfo();
        uint32 spellId = spellInfo->Id;

        if (player->getClass() == CLASS_SON_OF_ARUGAL && spellInfo->SpellFamilyName == 26 &&
            spellInfo->PowerType == POWER_HEALTH && spell->GetPowerCost() > 0 &&
            player->HasAura(SPELL_BLOODMAGE_THIRST_PASSIVE))
            ModifyAuraStacks(player, SPELL_BLOODMAGE_THIRST, 1);

        for (AscensionCompatData::ResourceGainRule const& rule :
             AscensionCompatData::ResourceGainRules)
        {
            if (!MatchesGainRule(player, spellId, rule) ||
                rule.Event != AscensionCompatData::ResourceGainEvent::Cast ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            ApplyGainRule(player, rule);
        }

        for (AscensionCompatData::NativePowerGainRule const& rule :
             AscensionCompatData::NativePowerGainRules)
        {
            if (!MatchesNativePowerRule(player, spellId, rule) ||
                rule.Event != AscensionCompatData::ResourceGainEvent::Cast ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            player->ModifyPower(static_cast<Powers>(rule.PowerType),
                rule.InternalAmount);
        }

        for (AscensionCompatData::ResourceCostRule const& rule :
             AscensionCompatData::ResourceCostRules)
        {
            if (!Matches(player, spellId, rule.ClassId, rule.FirstSpellId,
                    rule.LastSpellId))
                continue;

            if (rule.ClassId == CLASS_STORMBRINGER && rule.ResourceSpellId == SPELL_STORMBRINGER_STATIC &&
                player->HasAura(SPELL_STORMBRINGER_CHARGED_CONDUIT))
                break;

            if (rule.ClassId == CLASS_DEMON_HUNTER && player->CanCastDuringChannel(spellInfo))
                break;

            if (rule.PreserveCostAuraSpellId &&
                player->HasAura(rule.PreserveCostAuraSpellId) &&
                rule.PreserveCostChancePercent &&
                roll_chance_i(rule.PreserveCostChancePercent))
                break;

            if (rule.Consumption ==
                AscensionCompatData::ResourceConsumption::Fixed)
            {
                ModifyAuraStacks(player, rule.ResourceSpellId, -rule.Amount);
                ExtendUnshackleOnStaticDepleted(player, rule);
            }
            else if (rule.Consumption ==
                     AscensionCompatData::ResourceConsumption::All)
            {
                player->RemoveAurasDueToSpell(rule.ResourceSpellId);
                ExtendUnshackleOnStaticDepleted(player, rule);
            }
            else if (rule.ClassId == CLASS_STORMBRINGER && rule.ResourceSpellId == SPELL_STORMBRINGER_STATIC &&
                     rule.Amount > 0)
                ExtendUnshackleOnStaticDepleted(player, rule);
            break;
        }

        ConsumeReaperSouls(player, spell);
        SynchronizeThresholdResources(player);
    }

    static bool SpellDealsDamage(SpellInfo const* spellInfo)
    {
        return spellInfo &&
            (spellInfo->HasEffect(SPELL_EFFECT_SCHOOL_DAMAGE) ||
                spellInfo->HasEffect(SPELL_EFFECT_WEAPON_DAMAGE) ||
                spellInfo->HasEffect(SPELL_EFFECT_WEAPON_DAMAGE_NOSCHOOL) ||
                spellInfo->HasEffect(SPELL_EFFECT_WEAPON_PERCENT_DAMAGE) ||
                spellInfo->HasEffect(SPELL_EFFECT_NORMALIZED_WEAPON_DMG));
    }

    void OnSpellHitResult(Spell* spell, Unit* target, uint8 missInfo,
        uint32 damage, bool critical) const
    {
        if (!spell || !target)
            return;

        Player* player = spell->GetCaster()->ToPlayer();
        if (!player || !IsAscensionCustomClass(player) ||
            (spell->IsTriggered() && !IsStormbringerCastWhileCasting(player, spell)))
            return;

        bool successful = missInfo == SPELL_MISS_NONE;
        bool hostile = target != player && !player->IsFriendlyTo(target);
        bool damaging = damage > 0 || SpellDealsDamage(spell->GetSpellInfo());
        uint32 spellId = spell->GetSpellInfo()->Id;
        std::array<int8, 9> firstEventState = {};
        bool changed = false;

        for (AscensionCompatData::ResourceGainRule const& rule :
             AscensionCompatData::ResourceGainRules)
        {
            if (!MatchesGainRule(player, spellId, rule) ||
                rule.Event == AscensionCompatData::ResourceGainEvent::Cast ||
                rule.Event ==
                    AscensionCompatData::ResourceGainEvent::PeriodicDamageTick ||
                rule.Event == AscensionCompatData::ResourceGainEvent::Block ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            bool qualifies = false;
            bool firstOnly = false;
            switch (rule.Event)
            {
                case AscensionCompatData::ResourceGainEvent::FirstSuccessfulHostileTarget:
                    qualifies = successful && hostile;
                    firstOnly = true;
                    break;
                case AscensionCompatData::ResourceGainEvent::EachSuccessfulHostileTarget:
                    qualifies = successful && hostile;
                    break;
                case AscensionCompatData::ResourceGainEvent::FirstSuccessfulDamagingHit:
                    qualifies = successful && hostile && damaging;
                    firstOnly = true;
                    break;
                case AscensionCompatData::ResourceGainEvent::EachSuccessfulDamagingHit:
                    qualifies = successful && hostile && damaging;
                    break;
                case AscensionCompatData::ResourceGainEvent::FirstCriticalDamagingHit:
                    qualifies = successful && hostile && damaging && critical;
                    firstOnly = true;
                    break;
                case AscensionCompatData::ResourceGainEvent::EachCriticalDamagingHit:
                    qualifies = successful && hostile && damaging && critical;
                    break;
                default:
                    break;
            }

            if (!qualifies)
                continue;

            if (firstOnly)
            {
                uint8 eventIndex = static_cast<uint8>(rule.Event);
                if (!firstEventState[eventIndex])
                {
                    firstEventState[eventIndex] =
                        spell->TryMarkScriptEventHandled(eventIndex) ? 1 : -1;
                }
                if (firstEventState[eventIndex] < 0)
                    continue;
            }

            changed = ApplyGainRule(player, rule) || changed;
        }

        for (AscensionCompatData::NativePowerGainRule const& rule :
             AscensionCompatData::NativePowerGainRules)
        {
            if (!MatchesNativePowerRule(player, spellId, rule) ||
                rule.Event == AscensionCompatData::ResourceGainEvent::Cast ||
                rule.Event ==
                    AscensionCompatData::ResourceGainEvent::PeriodicDamageTick ||
                rule.Event == AscensionCompatData::ResourceGainEvent::Block ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            bool qualifies = false;
            bool firstOnly = false;
            switch (rule.Event)
            {
                case AscensionCompatData::ResourceGainEvent::FirstSuccessfulHostileTarget:
                    qualifies = successful && hostile;
                    firstOnly = true;
                    break;
                case AscensionCompatData::ResourceGainEvent::EachSuccessfulHostileTarget:
                    qualifies = successful && hostile;
                    break;
                case AscensionCompatData::ResourceGainEvent::FirstSuccessfulDamagingHit:
                    qualifies = successful && hostile && damaging;
                    firstOnly = true;
                    break;
                case AscensionCompatData::ResourceGainEvent::EachSuccessfulDamagingHit:
                    qualifies = successful && hostile && damaging;
                    break;
                case AscensionCompatData::ResourceGainEvent::FirstCriticalDamagingHit:
                    qualifies = successful && hostile && damaging && critical;
                    firstOnly = true;
                    break;
                case AscensionCompatData::ResourceGainEvent::EachCriticalDamagingHit:
                    qualifies = successful && hostile && damaging && critical;
                    break;
                default:
                    break;
            }

            if (!qualifies)
                continue;

            if (firstOnly)
            {
                uint8 eventIndex = static_cast<uint8>(rule.Event);
                if (!firstEventState[eventIndex])
                {
                    firstEventState[eventIndex] =
                        spell->TryMarkScriptEventHandled(eventIndex) ? 1 : -1;
                }
                if (firstEventState[eventIndex] < 0)
                    continue;
            }

            int32 amount = rule.InternalAmount;
            if (rule.AmountSpellId)
                if (SpellInfo const* amountSpell = sSpellMgr->GetSpellInfo(rule.AmountSpellId))
                    if (amountSpell->Effects[EFFECT_0].Effect == SPELL_EFFECT_ENERGIZE &&
                        amountSpell->Effects[EFFECT_0].MiscValue == rule.PowerType)
                        amount = amountSpell->Effects[EFFECT_0].CalcValue(player);

            player->ModifyPower(static_cast<Powers>(rule.PowerType), amount);
            changed = true;
        }

        if (changed)
            SynchronizeThresholdResources(player);
    }

    void OnPeriodicDamageTick(Unit* target, Unit* attacker, uint32 damage,
        SpellInfo const* spellInfo) const
    {
        if (!target || !attacker || !spellInfo)
            return;

        Creature const* creature = target->ToCreature();
        if (!damage && !(creature && creature->GetScriptName() == "npc_training_dummy"))
            return;

        Player* player = attacker->ToPlayer();
        if (!player || !IsAscensionCustomClass(player) || target == player ||
            player->IsFriendlyTo(target))
            return;

        bool changed = false;
        for (AscensionCompatData::ResourceGainRule const& rule :
             AscensionCompatData::ResourceGainRules)
        {
            if (rule.Event !=
                    AscensionCompatData::ResourceGainEvent::PeriodicDamageTick ||
                !MatchesGainRule(player, spellInfo->Id, rule) ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            changed = ApplyGainRule(player, rule) || changed;
        }

        for (AscensionCompatData::NativePowerGainRule const& rule :
             AscensionCompatData::NativePowerGainRules)
        {
            if (rule.Event !=
                    AscensionCompatData::ResourceGainEvent::PeriodicDamageTick ||
                !MatchesNativePowerRule(player, spellInfo->Id, rule) ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            player->ModifyPower(static_cast<Powers>(rule.PowerType),
                rule.InternalAmount);
            changed = true;
        }

        if (changed)
            SynchronizeThresholdResources(player);
    }

    void OnBlock(Player* player) const
    {
        if (!player || !IsAscensionCustomClass(player))
            return;

        bool changed = false;
        for (AscensionCompatData::ResourceGainRule const& rule :
             AscensionCompatData::ResourceGainRules)
        {
            if (rule.ClassId != player->getClass() ||
                rule.Event != AscensionCompatData::ResourceGainEvent::Block ||
                (rule.RequiredAuraSpellId &&
                    !player->HasAura(rule.RequiredAuraSpellId)) ||
                (rule.ForbiddenAuraSpellId &&
                    player->HasAura(rule.ForbiddenAuraSpellId)))
                continue;

            changed = ApplyGainRule(player, rule) || changed;
        }

        if (changed)
            SynchronizeThresholdResources(player);
    }

    void SendStatus(ChatHandler* handler) const
    {
        Player* player = handler ? handler->GetPlayer() : nullptr;
        if (!player)
            return;

        handler->PSendSysMessage("Ascension resource status for class {}:",
            uint32(player->getClass()));

        if (player->getClass() == CLASS_REAPER)
        {
            handler->PSendSysMessage("Runic Power: {}/{}",
                player->GetPower(POWER_RUNIC_POWER) / 10,
                player->GetMaxPower(POWER_RUNIC_POWER) / 10);
        }

        uint32 displayed = 0;
        for (AscensionCompatData::ResourceDisplay const& resource :
             AscensionCompatData::ResourceDisplays)
        {
            if (resource.ClassId != player->getClass())
                continue;

            uint32 maximum = resource.DisplayMaximum;
            if (!maximum)
            {
                if (SpellInfo const* spellInfo =
                        sSpellMgr->GetSpellInfo(resource.SpellId))
                    maximum = spellInfo->StackAmount;
            }

            handler->PSendSysMessage("{} ({}): {}/{}", resource.Name,
                resource.SpellId, uint32(GetAuraStacks(player, resource.SpellId)),
                maximum);
            ++displayed;
        }

        for (AscensionCompatData::ResourceThresholdRule const& threshold :
             AscensionCompatData::ResourceThresholdRules)
        {
            if (threshold.ClassId != player->getClass())
                continue;

            handler->PSendSysMessage(
                "Threshold {} ({} {}): {}",
                threshold.ThresholdSpellId, threshold.Amount,
                threshold.ResourceSpellId,
                player->HasAura(threshold.ThresholdSpellId) ? "active" :
                                                               "inactive");
        }

        if (!displayed && player->getClass() != CLASS_REAPER)
            handler->SendSysMessage(
                "This class has no separate Ascension resource widget.");
    }

private:
    static bool ApplyGainRule(Player* player,
        AscensionCompatData::ResourceGainRule const& rule)
    {
        if (!rule.ChancePercent ||
            (rule.ChancePercent < 100 && !roll_chance_i(rule.ChancePercent)))
            return false;

        if (rule.Mutation ==
            AscensionCompatData::ResourceMutation::AuraStacks)
        {
            ModifyAuraStacks(player, rule.ResourceSpellId, rule.Amount);
            return true;
        }

        for (int16 count = 0; count < rule.Amount; ++count)
            player->CastSpell(player, rule.ResourceSpellId, true);
        return true;
    }

    static bool Matches(Player const* player, uint32 spellId, uint8 classId,
        uint32 firstSpellId, uint32 lastSpellId)
    {
        return player->getClass() == classId && spellId >= firstSpellId &&
               spellId <= lastSpellId;
    }

    static bool MatchesGainRule(Player const* player, uint32 spellId,
        AscensionCompatData::ResourceGainRule const& rule)
    {
        return player->getClass() == rule.ClassId &&
            ((!rule.FirstSpellId && !rule.LastSpellId) ||
                (spellId >= rule.FirstSpellId &&
                    spellId <= rule.LastSpellId));
    }

    static bool MatchesNativePowerRule(Player const* player, uint32 spellId,
        AscensionCompatData::NativePowerGainRule const& rule)
    {
        return player->getClass() == rule.ClassId &&
            ((!rule.FirstSpellId && !rule.LastSpellId) ||
                (spellId >= rule.FirstSpellId &&
                    spellId <= rule.LastSpellId));
    }

    static uint8 GetAuraStacks(Unit const* unit, uint32 spellId)
    {
        if (Aura const* aura = unit->GetAura(spellId))
            return aura->GetStackAmount();
        return 0;
    }

    static void ModifyAuraStacks(Player* player, uint32 spellId, int32 amount)
    {
        if (!amount)
            return;

        if (HandleAscensionReaperResource(player, spellId, amount))
            return;

        if (AscensionPyromancer::Resource(player, spellId, amount))
            return;

        if (AscensionCultist::Resource(player, spellId, amount))
            return;

        if (AscensionVenomancer::Resource(player, spellId, amount))
            return;

        if (AscensionTinker::Resource(player, spellId, amount))
            return;

        if (AscensionSunCleric::Resource(player, spellId, amount))
            return;

        if (spellId == SPELL_PRIMALIST_EARTHSHAPING && amount > 0 &&
            HandleAscensionPrimalistEarthshapingGain(player))
            return;

        if (spellId == 800058 && amount > 0)
            AscensionFelsworn::Generated(player, uint32(amount));

        if (Aura* aura = player->GetAura(spellId))
        {
            bool preserveDuration = amount > 0 &&
                spellId == SPELL_PRIMALIST_EARTHSHAPING;
            int32 remaining = aura->GetDuration();
            aura->ModStackAmount(amount);
            if (preserveDuration)
                aura->SetDuration(remaining);
            return;
        }

        if (amount < 0)
            return;

        if (Aura* aura = player->AddAura(spellId, player))
            if (amount > 1)
                aura->ModStackAmount(amount - 1);
    }

    static bool HarvestTimePreserves(Player const* player, SpellInfo const* spellInfo)
    {
        if (spellInfo->CasterAuraSpell != SPELL_REAPER_SOUL_INFUSION ||
            !player->HasAura(SPELL_REAPER_HARVEST_TIME))
            return false;

        SpellInfo const* harvestTime = sSpellMgr->GetSpellInfo(SPELL_REAPER_HARVEST_TIME);
        if (!harvestTime)
            return false;

        float const preserveChance = std::abs(harvestTime->Effects[EFFECT_1].CalcValue());
        return roll_chance_f(preserveChance);
    }

    static bool WasAvoidedByEveryTarget(Player const* player, Spell* spell)
    {
        bool external = false;
        for (TargetInfo const& hit : *spell->GetUniqueTargetInfo())
        {
            if (hit.targetGUID == player->GetGUID())
                continue;

            if (hit.missCondition != SPELL_MISS_MISS && hit.missCondition != SPELL_MISS_DODGE &&
                hit.missCondition != SPELL_MISS_PARRY)
                return false;

            external = true;
        }
        return external;
    }

    static void ExtendUnshackleOnStaticDepleted(Player* player,
        AscensionCompatData::ResourceCostRule const& rule)
    {
        if (rule.ClassId != CLASS_STORMBRINGER ||
            rule.ResourceSpellId != SPELL_STORMBRINGER_STATIC ||
            !player->HasSpell(SPELL_STORMBRINGER_WRATH_OF_ALAKIR))
            return;

        player->CastSpell(player, SPELL_STORMBRINGER_UNSHACKLE_EXTENSION, true);
    }

    static void ConsumeReaperSouls(Player* player, Spell* spell)
    {
        if (player->getClass() != CLASS_REAPER)
            return;

        SpellInfo const* spellInfo = spell->GetSpellInfo();

        if (HarvestTimePreserves(player, spellInfo))
            return;

        bool const requiresSoulInfusion = spellInfo->CasterAuraSpell == SPELL_REAPER_SOUL_INFUSION &&
            player->HasAura(SPELL_REAPER_SOUL_INFUSION);

        uint32 spellId = spellInfo->Id;
        if (std::find(REAPER_ALL_SOUL_CONSUMERS.begin(),
                REAPER_ALL_SOUL_CONSUMERS.end(), spellId) !=
            REAPER_ALL_SOUL_CONSUMERS.end())
        {
            if (WasAvoidedByEveryTarget(player, spell))
                return;

            player->RemoveAurasDueToSpell(SPELL_REAPER_REAPED_SOUL);
            player->RemoveAurasDueToSpell(SPELL_REAPER_SOUL_INFUSION);
            if (requiresSoulInfusion)
                ApplyAscensionReaperSoulInfusionSpent(player);
            return;
        }

        if (requiresSoulInfusion && !WasAvoidedByEveryTarget(player, spell))
        {
            player->CastSpell(player, SPELL_REAPER_SOUL_INFUSION_REMOVER, true);
            ApplyAscensionReaperSoulInfusionSpent(player);
            return;
        }

        for (std::pair<uint32, uint32> const& range :
             REAPER_ONE_SOUL_CONSUMERS)
        {
            if (spellId >= range.first && spellId <= range.second)
            {
                ModifyAuraStacks(player, SPELL_REAPER_REAPED_SOUL, -1);
                return;
            }
        }
    }

    void DecayStatic(Player* player, uint32 diff) const
    {
        ObjectGuid const guid = player->GetGUID();
        uint8 const stacks = GetAuraStacks(player, SPELL_STORMBRINGER_STATIC);
        if (player->getClass() != CLASS_STORMBRINGER || !player->IsAlive() || !stacks || player->IsInCombat())
        {
            ForgetStaticDecay(guid);
            return;
        }

        if (uint32 const loss = AdvanceStaticDecay(guid, stacks, diff))
            ModifyAuraStacks(player, SPELL_STORMBRINGER_STATIC, -int32(loss));
    }

    uint32 AdvanceStaticDecay(ObjectGuid guid, uint8 stacks, uint32 diff) const
    {
        constexpr uint32 graceMs = 5000;
        constexpr uint32 intervalMs = 1000;
        std::lock_guard<std::mutex> lock(_staticDecayTimersLock);
        uint32& timer = _staticDecayTimers[guid];
        uint64 const elapsed = uint64(timer) + diff;
        if (elapsed < graceMs + intervalMs)
        {
            timer = uint32(elapsed);
            return 0;
        }

        uint32 const loss = uint32(std::min<uint64>(stacks, (elapsed - graceMs) / intervalMs));
        if (loss == stacks)
            _staticDecayTimers.erase(guid);
        else
            timer = graceMs + uint32((elapsed - graceMs) % intervalMs);
        return loss;
    }

    void ForgetStaticDecay(ObjectGuid guid) const
    {
        std::lock_guard<std::mutex> lock(_staticDecayTimersLock);
        _staticDecayTimers.erase(guid);
    }

    static void SynchronizeThresholdResources(Player* player)
    {
        for (AscensionCompatData::ResourceThresholdRule const& rule :
             AscensionCompatData::ResourceThresholdRules)
        {
            if (rule.ClassId != player->getClass())
                continue;

            bool meetsThreshold =
                GetAuraStacks(player, rule.ResourceSpellId) >= rule.Amount;
            if (meetsThreshold && !player->HasAura(rule.ThresholdSpellId))
            {
                player->CastSpell(player, rule.ThresholdSpellId, true);
            }
            else if (!meetsThreshold &&
                     player->HasAura(rule.ThresholdSpellId))
            {
                player->RemoveAurasDueToSpell(rule.ThresholdSpellId);
            }
        }

        if (player->getClass() == CLASS_PYROMANCER)
        {
            while (GetAuraStacks(player, SPELL_PYROMANCER_HEAT) >=
                   PYROMANCER_HEAT_PER_EMBER)
            {
                ModifyAuraStacks(player, SPELL_PYROMANCER_HEAT,
                    -PYROMANCER_HEAT_PER_EMBER);
                ModifyAuraStacks(player, SPELL_PYROMANCER_EMBER, 1);
            }
        }

        if (player->getClass() == CLASS_REAPER &&
            GetAuraStacks(player, SPELL_REAPER_SOUL_FRAGMENT) >=
                REAPER_SOUL_FRAGMENT_COST)
        {
            while (GetAuraStacks(player, SPELL_REAPER_SOUL_FRAGMENT) >=
                   REAPER_SOUL_FRAGMENT_COST)
            {
                ModifyAuraStacks(player, SPELL_REAPER_SOUL_FRAGMENT,
                    -REAPER_SOUL_FRAGMENT_COST);
                ModifyAuraStacks(player, SPELL_REAPER_REAPED_SOUL, 1);
            }
        }

        if (player->getClass() == CLASS_REAPER &&
            GetAuraStacks(player, SPELL_REAPER_REAPED_SOUL) >= 3 &&
            !player->HasAura(SPELL_REAPER_SOUL_INFUSION))
        {
            player->CastSpell(player, SPELL_REAPER_SOUL_INFUSION, true);
            ApplyAscensionReaperSoulInfusionGained(player);
        }
    }

    mutable std::mutex _staticDecayTimersLock;
    mutable std::unordered_map<ObjectGuid, uint32> _staticDecayTimers;
};

} // namespace

void AscensionResourcesValidate() { AscensionResourceService::Instance().ValidateDefinitions(); }
void AscensionResourcesOnLogin(Player* player) { AscensionResourceService::Instance().OnPlayerLogin(player); }
void AscensionResourcesOnUpdate(Player* player, uint32 diff) { AscensionResourceService::Instance().OnPlayerUpdate(player, diff); }
void AscensionResourcesOnLogout(Player* player) { AscensionResourceService::Instance().OnPlayerLogout(player); }
bool AscensionResourcesCanPrepare(Spell* spell) { return AscensionResourceService::Instance().CanPrepare(spell); }
void AscensionResourcesCheckCast(Spell* spell, SpellCastResult& result) { AscensionResourceService::Instance().CheckCast(spell, result); }
void AscensionResourcesOnCast(Spell* spell) { AscensionResourceService::Instance().OnSpellCast(spell); }
void AscensionResourcesOnHit(Spell* spell, Unit* target, uint8 missInfo, uint32 damage, bool critical)
{
    AscensionResourceService::Instance().OnSpellHitResult(spell, target, missInfo, damage, critical);
}
void AscensionResourcesOnBlock(Player* player) { AscensionResourceService::Instance().OnBlock(player); }
void AscensionResourcesOnPeriodicTick(Unit* target, Unit* attacker, uint32 damage, SpellInfo const* spellInfo)
{
    AscensionResourceService::Instance().OnPeriodicDamageTick(target, attacker, damage, spellInfo);
}
void AscensionResourcesSendStatus(ChatHandler* handler) { AscensionResourceService::Instance().SendStatus(handler); }
