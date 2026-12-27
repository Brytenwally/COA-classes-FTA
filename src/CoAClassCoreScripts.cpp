// Connects the core's script hooks to the CoA class mechanics.
// Ported from the class parts of CoA's AscensionCompat scripts
// (azerothcore-wotlk-coa src/server/coa/AscensionCompat.cpp: the player,
// AllSpell, Unit and changelog global scripts).

#include "AscensionDungeonRoles.h"
#include "AscensionSpecialization.h"
#include "AscensionBarbarianScaling.h"
#include "AscensionBloodmageDarkwing.h"
#include "AscensionBloodmageHemoglobe.h"
#include "AscensionChronomancerTalents.h"
#include "AscensionClassMechanics.h"
#include "AscensionClassMechanics19To25.h"
#include "AscensionClassMechanics26To32.h"
#include "AscensionClassTuning.h"
#include "AscensionPrimalistEarthquake.h"
#include "AscensionPrimalistEarthshaping.h"
#include "AscensionPrimalistSpiritBeast.h"
#include "AscensionPrimalistWeapons.h"
#include "AscensionRangerTalents.h"
#include "AscensionReaperDeathwind.h"
#include "AscensionReaperPainmail.h"
#include "AscensionReaperScytheRush.h"
#include "AscensionReaperSoulStrike.h"
#include "AscensionResourceService.h"
#include "AscensionRunemasterTalents.h"
#include "AscensionVenomancerCatalyst.h"
#include "CoAClassesConfig.h"
#include "Player.h"
#include "ScriptMgr.h"
#include "Spell.h"
#include "SpellAuras.h"
#include "World.h"

namespace
{
bool Enabled() { return CoAClassesConfig::Enabled(); }
}

class CoAClassWorldScript : public WorldScript
{
public:
    CoAClassWorldScript() : WorldScript("CoAClassWorldScript", { WORLDHOOK_ON_AFTER_CONFIG_LOAD, WORLDHOOK_ON_STARTUP }) { }

    void OnAfterConfigLoad(bool /*reload*/) override
    {
        CoAClassesConfig::Load();

        // The core has just read CharacterCreating.Disabled.ClassMask from worldserver.conf (also on
        // .reload config); add the stock classes to it. Bots and GMs skip this check.
        if (CoAClassesConfig::Enabled() && CoAClassesConfig::StockClassesDisabled())
        {
            uint32 stock = 0;
            for (uint8 classId = CLASS_WARRIOR; classId <= CLASS_DRUID; ++classId)
                stock |= 1u << (classId - 1);
            sWorld->setIntConfig(CONFIG_CHARACTER_CREATING_DISABLED_CLASSMASK,
                sWorld->getIntConfig(CONFIG_CHARACTER_CREATING_DISABLED_CLASSMASK) | stock);
        }
    }

    void OnStartup() override
    {
        if (Enabled())
            AscensionResourcesValidate();
    }
};

class CoAClassGlobalScript : public GlobalScript
{
public:
    CoAClassGlobalScript() : GlobalScript("CoAClassGlobalScript", { GLOBALHOOK_ON_LOAD_SPELL_CUSTOM_ATTR }) { }

    void OnLoadSpellCustomAttr(SpellInfo* spellInfo) override
    {
        if (!Enabled() || !spellInfo)
            return;

        ApplyAscensionClassMechanics(spellInfo);
        ApplyAscensionPrimalistEarthquakeContract(spellInfo);
        ApplyAscensionPrimalistEarthshapingContracts(spellInfo);
        ApplyAscensionPrimalistSpiritBeastContract(spellInfo);
        ApplyAscensionPrimalistWeaponsContract(spellInfo);
        ApplyAscensionRunemasterTalentContracts(spellInfo);
        ApplyAscensionManuscriptionContracts(spellInfo);
        ApplyAscensionRunemasterTravelContracts(spellInfo);
        ApplyAscensionRangerTalentContracts(spellInfo);
        ApplyAscensionChronomancerTalentContracts(spellInfo);
        ApplyAscensionVenomancerCatalystContract(spellInfo);
        ApplyAscensionReaperDeathwindContracts(spellInfo);
        ApplyAscensionReaperScytheRushContracts(spellInfo);
        ApplyAscensionBloodmageHemoglobeContract(spellInfo);
        AscensionClassTuning::DisablePvpHealingTuning(spellInfo);
    }
};

class CoAClassPlayerScript : public PlayerScript
{
public:
    CoAClassPlayerScript()
        : PlayerScript("CoAClassPlayerScript", { PLAYERHOOK_ON_LOGIN, PLAYERHOOK_ON_LOGOUT, PLAYERHOOK_ON_UPDATE,
              PLAYERHOOK_ON_FORGOT_SPELL, PLAYERHOOK_ON_AFTER_SET_VISIBLE_ITEM_SLOT, PLAYERHOOK_ON_PLAYER_IS_CLASS,
              PLAYERHOOK_ON_SELECT_LFG_ROLES }) { }

    void OnPlayerLogin(Player* player) override
    {
        if (!Enabled())
            return;

        SynchronizeAscensionClassMechanics(player);
        AscensionResourcesOnLogin(player);
    }

    void OnPlayerLogout(Player* player) override
    {
        AscensionResourcesOnLogout(player);
    }

    void OnPlayerUpdate(Player* player, uint32 diff) override
    {
        if (Enabled())
            AscensionResourcesOnUpdate(player, diff);
    }

    void OnPlayerForgotSpell(Player* player, uint32 spellId) override
    {
        if (spellId == 537218)
            RemoveAscensionPrimalistWeapons(player);
    }

    void OnPlayerAfterSetVisibleItemSlot(Player* player, uint8 slot, Item* /*item*/) override
    {
        if (slot == EQUIPMENT_SLOT_MAINHAND && Enabled())
            ReconcileAscensionPrimalistWeapon(player);
    }

    // A CoA class queues for the roles of its specialization. No role at all is a declined role check. The client
    // drops the roles it thinks a CoA class can't play, so the choice its interface reported counts instead.
    void OnPlayerSelectLfgRoles(Player* player, uint8& roles) override
    {
        if (Enabled() && player && IsAscensionCustomClassId(player->getClass()) && (roles & AscensionDungeonRoles::Any))
        {
            if (uint8 const chosen = AscensionDungeonRoles::Chosen(player); chosen & AscensionDungeonRoles::Any)
                roles = chosen;
            roles = AscensionDungeonRoles::Allowed(GetAscensionActiveSpecialization(player), roles);
        }
    }

    // A CoA class counts as its legacy class for stats, skills and the gear it
    // may equip (GetLegacyClassForCustomClass), as on CoA.
    Optional<bool> OnPlayerIsClass(Player const* player, Classes playerClass, ClassContext context) override
    {
        if (!Enabled())
            return std::nullopt;

        Classes actualClass = Classes(player->getClass());
        if (actualClass == playerClass)
            return true;

        if (!IsAscensionClass(actualClass))
            return std::nullopt;

        if (context == CLASS_CONTEXT_PET && playerClass == CLASS_HUNTER && HasAscensionPrimalistHunterPetContext(player))
            return true;

        switch (context)
        {
            case CLASS_CONTEXT_STATS:
            case CLASS_CONTEXT_SKILL:
            case CLASS_CONTEXT_EQUIP_RELIC:
            case CLASS_CONTEXT_EQUIP_SHIELDS:
            case CLASS_CONTEXT_EQUIP_ARMOR_CLASS:
            case CLASS_CONTEXT_WEAPON_SWAP:
                return GetLegacyClassForCustomClass(actualClass) == playerClass;
            default:
                return std::nullopt;
        }
    }
};

class CoAClassAllSpellScript : public AllSpellScript
{
public:
    CoAClassAllSpellScript()
        : AllSpellScript("CoAClassAllSpellScript", { ALLSPELLHOOK_ON_SPELL_CHECK_CAST, ALLSPELLHOOK_CAN_PREPARE,
              ALLSPELLHOOK_ON_CAST, ALLSPELLHOOK_ON_BEFORE_EFFECTS, ALLSPELLHOOK_ON_CALCULATED_TARGET,
              ALLSPELLHOOK_ON_HIT_RESULT, ALLSPELLHOOK_ON_SUCCESSFUL_INTERRUPT }) { }

    void OnSpellCheckCast(Spell* spell, bool /*strict*/, SpellCastResult& result) override
    {
        if (Enabled())
            AscensionResourcesCheckCast(spell, result);
    }

    bool CanPrepare(Spell* spell, SpellCastTargets const* /*targets*/, AuraEffect const* /*triggeredByAura*/) override
    {
        if (!Enabled())
            return true;

        return CanPrepareAscensionClassMechanics19To25(spell) && AscensionResourcesCanPrepare(spell);
    }

    void OnSpellCast(Spell* spell, Unit* /*caster*/, SpellInfo const* /*spellInfo*/, bool /*skipCheck*/) override
    {
        if (!Enabled())
            return;

        AscensionResourcesOnCast(spell);
        HandleAscensionClassMechanicsCast(spell);
    }

    void OnSpellBeforeEffects(Spell* spell, Unit* /*caster*/, SpellInfo const* /*spellInfo*/) override
    {
        if (!Enabled())
            return;

        PrepareAscensionClassMechanicsCast(spell);
        PrepareAscensionBarbarianScaling(spell);
        PrepareAscensionBloodmageBatBite(spell);
    }

    void OnSpellCalculatedTarget(Spell* spell, Unit* target, TargetInfo& targetInfo) override
    {
        if (!Enabled() || !spell)
            return;

        if (Player* player = spell->GetCaster()->ToPlayer())
            HandleAscensionClassMechanicsCalculatedTarget(spell, player, target, targetInfo);
    }

    void OnSpellHitResult(Spell* spell, Unit* target, uint8 missInfo, uint32 damage, uint32 healing, bool critical) override
    {
        if (!Enabled() || !spell)
            return;

        if (Player* player = spell->GetCaster()->ToPlayer())
        {
            AscensionResourcesOnHit(spell, target, missInfo, damage, critical);
            HandleAscensionClassMechanicsHit(spell, player, target, missInfo, damage, healing, critical);
            HandleAscensionReaperSoulStrikeHit(spell, player, target, missInfo);
            HandleAscensionReaperPainmailHit(spell, player, target, missInfo, damage);
        }
    }

    void OnSpellSuccessfulInterrupt(Spell* spell, Unit* /*target*/) override
    {
        if (!Enabled() || !spell)
            return;

        if (Player* player = spell->GetCaster()->ToPlayer())
            HandleAscensionClassMechanics26To32SuccessfulInterrupt(spell, player);
    }
};

class CoAClassUnitScript : public UnitScript
{
public:
    CoAClassUnitScript()
        : UnitScript("CoAClassUnitScript", true, { UNITHOOK_ON_BLOCK, UNITHOOK_ON_PERIODIC_DAMAGE_RESULT,
              UNITHOOK_ON_AURA_APPLY, UNITHOOK_ON_AURA_REMOVE }) { }

    void OnBlock(Unit* victim, Unit* /*attacker*/) override
    {
        if (!Enabled() || !victim || !victim->IsPlayer())
            return;

        Player* player = victim->ToPlayer();
        AscensionResourcesOnBlock(player);
        HandleAscensionClassMechanicsBlock(player);
    }

    void OnPeriodicDamageResult(Unit* target, Unit* attacker, uint32 damage, SpellInfo const* spellInfo) override
    {
        if (Enabled())
            AscensionResourcesOnPeriodicTick(target, attacker, damage, spellInfo);
    }

    void OnAuraApply(Unit* unit, Aura* aura) override
    {
        if (Enabled() && unit && unit->IsPlayer() && aura)
            HandleAscensionClassMechanicsAuraApply(unit->ToPlayer(), aura->GetId());
    }

    void OnAuraRemove(Unit* unit, AuraApplication* aurApp, AuraRemoveMode mode) override
    {
        if (Enabled() && unit && unit->IsPlayer() && aurApp && aurApp->GetBase())
            HandleAscensionClassMechanicsAuraRemove(unit->ToPlayer(), aurApp->GetBase()->GetId(),
                mode == AURA_REMOVE_BY_DEATH);
    }
};

void AddCoAClassCoreScripts()
{
    new CoAClassWorldScript();
    new CoAClassGlobalScript();
    new CoAClassPlayerScript();
    new CoAClassAllSpellScript();
    new CoAClassUnitScript();
}
