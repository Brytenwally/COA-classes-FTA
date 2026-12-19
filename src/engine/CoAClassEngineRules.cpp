/*
 * Class rules that CoA keeps inside its core (StatSystem.cpp, Unit.cpp).
 * On FTA they run from the module through existing script hooks, so the core
 * stays free of per-class code.
 */

#include "CoAClassesConfig.h"
#include "Player.h"
#include "ScriptMgr.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"

namespace
{
    constexpr uint32 SPELL_BARBARIAN_DEFIANCE = 806228;

    // CoA Unit::GetHealthBasedDamageTakenMultiplier: Defiance reduces damage taken by 30-80%,
    // more the lower the Barbarian's health.
    float HealthBasedDamageTakenMultiplier(Unit const* target)
    {
        if (target && target->IsPlayer() && target->getClass() == CLASS_BARBARIAN &&
            target->HasAura(SPELL_BARBARIAN_DEFIANCE))
            return 0.2f + 0.5f * target->GetHealthPct() / 100.0f;
        return 1.0f;
    }

    template <typename T>
    void ApplyDamageTakenMultiplier(Unit const* target, T& damage)
    {
        float const multiplier = HealthBasedDamageTakenMultiplier(target);
        if (multiplier != 1.0f && damage > 0)
            damage = T(float(damage) * multiplier);
    }
}

class CoAClassEngineUnitScript : public UnitScript
{
public:
    CoAClassEngineUnitScript() : UnitScript("CoAClassEngineUnitScript", true,
        { UNITHOOK_MODIFY_MELEE_DAMAGE, UNITHOOK_MODIFY_SPELL_DAMAGE_TAKEN, UNITHOOK_MODIFY_PERIODIC_DAMAGE_AURAS_TICK }) { }

    void ModifyMeleeDamage(Unit* target, Unit* /*attacker*/, uint32& damage) override
    {
        if (CoAClassesConfig::Enabled())
            ApplyDamageTakenMultiplier(target, damage);
    }

    void ModifySpellDamageTaken(Unit* target, Unit* /*attacker*/, int32& damage, SpellInfo const* /*spellInfo*/) override
    {
        if (CoAClassesConfig::Enabled())
            ApplyDamageTakenMultiplier(target, damage);
    }

    void ModifyPeriodicDamageAurasTick(Unit* target, Unit* /*attacker*/, uint32& damage, SpellInfo const* /*spellInfo*/) override
    {
        if (CoAClassesConfig::Enabled())
            ApplyDamageTakenMultiplier(target, damage);
    }
};

void AddCoAClassEngineRules()
{
    new CoAClassEngineUnitScript();
}
